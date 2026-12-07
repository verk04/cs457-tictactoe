#!/usr/bin/env python3
# server.py - tic-tac-toe server
# Main thread accepts connections, each player gets a worker thread,
# and all game state is protected by one lock (see sprint_2_concurrency.md).
# If a player drops mid-game, their seat and the game are held for a grace
# period so they can reconnect and pick up where they left off.
# Usage: python3 server.py -p 8080 [-g 60]

import argparse
import random
import socket
import sys
import threading

from protocol import MessageReader, port_type, send_msg

HOST = "0.0.0.0"
PLAYER_IDS = ("Player 1", "Player 2")
BOARD_MARK = {"Player 1": "P1", "Player 2": "P2"}
EMPTY = "-"
DEFAULT_GRACE = 60  # seconds a dropped player has to reconnect

# FSM states from sprint_1_fsm.md
INIT = "INIT"
WAITING_FOR_PLAYERS = "WAITING_FOR_PLAYERS"
GAME_START = "GAME_START"
PLAYER_TURN = "PLAYER_TURN"
EVALUATE_MOVE = "EVALUATE_MOVE"
CHECK_WIN_DRAW = "CHECK_WIN_DRAW"
GAME_OVER = "GAME_OVER"
CLEANUP = "CLEANUP"

# board indexes for every winning line
WIN_LINES = (
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
)


def other_player(player_id):
    return "Player 2" if player_id == "Player 1" else "Player 1"


class GameState:
    # Everything the threads share. Public methods take the lock;
    # methods starting with _ expect the lock to already be held.

    def __init__(self, grace):
        self.state_lock = threading.Lock()
        self.grace = grace
        self.players = {}       # player_id -> socket (None while dropped)
        self.names = {}         # player_id -> alias the client sent
        self.aliases = {}       # player_id -> alias, or None if not given
        self.disconnected = {}  # player_id -> grace period timer
        self.board = [EMPTY] * 9
        self.active_player = None
        self.scores = {"Player 1": 0, "Player 2": 0, "draws": 0}
        self.state = INIT
        self._transition(WAITING_FOR_PLAYERS)

    def join(self, sock, name):
        # called when a client sends CONNECT. Returns its player_id,
        # or None if there's no seat for it.
        with self.state_lock:
            if self.disconnected:
                return self._reconnect(sock, name)

            if self.state != WAITING_FOR_PLAYERS:
                return None
            for player_id in PLAYER_IDS:
                if player_id not in self.players:
                    break
            else:
                return None

            self.players[player_id] = sock
            self.names[player_id] = name or player_id
            self.aliases[player_id] = name
            print(f"[SERVER] {player_id} joined "
                  f"(alias: {self.names[player_id]})")

            if len(self.players) < len(PLAYER_IDS):
                self._send(sock, {"msg_type": "LOBBY_WAIT",
                                  "message": "Waiting for opponent..."})
            else:
                self._start_game()
            return player_id

    def handle_move(self, player_id, sock, msg):
        # the whole move is checked and applied inside the lock so two
        # threads can't both change the board at the same time
        with self.state_lock:
            if self.players.get(player_id) is not sock:
                return

            if self.state != PLAYER_TURN:
                self._send_error(sock, "The game has not started yet.")
                return
            if msg.get("player_id") != player_id:
                self._send_error(sock, "player_id does not match your "
                                       "connection.")
                return
            if player_id != self.active_player:
                self._send_error(sock, "It is not your turn.")
                return

            self._transition(EVALUATE_MOVE)
            cell = msg.get("cell")
            if not self._is_valid_cell(cell):
                # bad move, same player tries again
                self._send_error(sock, "Invalid move. Pick an empty cell "
                                       "from 1 to 9.")
                self._transition(PLAYER_TURN)
                return

            self.board[cell - 1] = BOARD_MARK[player_id]
            print(f"[SERVER] {player_id} placed {BOARD_MARK[player_id]} "
                  f"in cell {cell}")

            self._transition(CHECK_WIN_DRAW)
            winner = self._check_winner()
            round_ended = winner is not None or EMPTY not in self.board
            next_player = None if round_ended else other_player(player_id)

            self._broadcast({"msg_type": "STATE_UPDATE",
                             "board": self.board,
                             "active_player": next_player})

            if not round_ended:
                self.active_player = next_player
                self._transition(PLAYER_TURN)
                return

            if winner:
                self.scores[winner] += 1
                result = f"{winner} wins"
            else:
                self.scores["draws"] += 1
                result = "Draw - the board is full"

            # round over: send the result, then start the next round with
            # the same players so the scores keep adding up
            self._transition(GAME_OVER)
            print(f"[SERVER] Round over: {result}")
            self._broadcast({"msg_type": "GAME_OVER", "result": result,
                             "scores": self.scores, "match_over": False})
            self._start_game()

    def handle_disconnect(self, player_id, sock, reason, on_purpose):
        with self.state_lock:
            if self.players.get(player_id) is not sock:
                return  # already cleaned up

            print(f"[SERVER] {player_id} connection lost: {reason}")

            if self.state == WAITING_FOR_PLAYERS:
                # nobody is playing yet, just free the seat
                del self.players[player_id]
                self.names.pop(player_id, None)
                self.aliases.pop(player_id, None)
                return

            if on_purpose:
                # player typed q, so they forfeit right away
                winner = other_player(player_id)
                self.scores[winner] += 1
                self._end_match(f"{winner} wins - opponent quit")
                return

            # dropped mid-game: keep everything and wait for them to come back
            self.players[player_id] = None
            timer = threading.Timer(self.grace, self._grace_expired,
                                    args=(player_id, sock))
            timer.daemon = True
            self.disconnected[player_id] = (timer, sock)
            timer.start()
            print(f"[SERVER] {player_id} marked TEMPORARILY_DISCONNECTED, "
                  f"holding game state for {self.grace}s")
            print(f"[SERVER] Saved state: board={self.board} "
                  f"active_player={self.active_player} "
                  f"scores={self.scores}")
            self._broadcast({"msg_type": "OPPONENT_DISCONNECTED",
                             "player_id": player_id,
                             "grace_seconds": self.grace})

    # ---------------- helpers (lock already held) ----------------

    def _reconnect(self, sock, name):
        # find the dropped seat this client belongs to. If the player
        # joined with an alias, they have to use the same one to get back
        # in, so nobody else can take over their seat.
        player_id = None
        for pid in self.disconnected:
            if self.aliases.get(pid) == name:
                player_id = pid
                break
        if player_id is None:
            print(f"[SERVER] Rejected reconnect, alias '{name}' does not "
                  "match a disconnected player")
            return None

        timer, _ = self.disconnected.pop(player_id)
        timer.cancel()
        self.players[player_id] = sock
        print(f"[SERVER] {player_id} reconnected, re-attached new socket")

        # the returning player gets the full saved state
        self._send(sock, {"msg_type": "STATE_RESUME",
                          "player_id": player_id,
                          "board": self.board,
                          "active_player": self.active_player,
                          "scores": self.scores})
        # the other player gets the same info, just to display
        opponent = self.players.get(other_player(player_id))
        if opponent is not None:
            self._send(opponent, {"msg_type": "OPPONENT_RECONNECTED",
                                  "player_id": player_id,
                                  "board": self.board,
                                  "active_player": self.active_player,
                                  "scores": self.scores})
        return player_id

    def _grace_expired(self, player_id, old_sock):
        # runs on the timer's thread if the player never came back
        with self.state_lock:
            entry = self.disconnected.get(player_id)
            if entry is None or entry[1] is not old_sock:
                return  # they reconnected, or this timer is old
            del self.disconnected[player_id]
            print(f"[SERVER] {player_id} did not reconnect within "
                  f"{self.grace}s")
            winner = other_player(player_id)
            if self.players.get(winner) is not None:
                self.scores[winner] += 1
                self._end_match(f"{winner} wins - opponent disconnected")
            else:
                self._end_match("Both players left")

    def _transition(self, new_state):
        print(f"[FSM] {self.state} -> {new_state}")
        self.state = new_state

    def _start_game(self):
        self._transition(GAME_START)
        self.board = [EMPTY] * 9
        self.active_player = random.choice(PLAYER_IDS)

        # each client also gets told which player it is
        for player_id, sock in self.players.items():
            self._send(sock, {"msg_type": "GAME_START",
                              "first_turn": self.active_player,
                              "player_id": player_id})

        self._transition(PLAYER_TURN)
        self._broadcast({"msg_type": "STATE_UPDATE",
                         "board": self.board,
                         "active_player": self.active_player})

    def _end_match(self, result):
        self._transition(GAME_OVER)
        print(f"[SERVER] Match over: {result}")
        self._broadcast({"msg_type": "GAME_OVER", "result": result,
                         "scores": self.scores, "match_over": True})

        # close this match's sockets and go back to the lobby
        self._transition(CLEANUP)
        for timer, _ in self.disconnected.values():
            timer.cancel()
        self.disconnected.clear()
        for sock in self.players.values():
            if sock is None:
                continue
            try:
                sock.shutdown(socket.SHUT_RDWR)  # unblocks that thread's recv
            except OSError:
                pass
            sock.close()
        self.players.clear()
        self.names.clear()
        self.aliases.clear()
        self.board = [EMPTY] * 9
        self.active_player = None
        self._transition(WAITING_FOR_PLAYERS)

    def _is_valid_cell(self, cell):
        if not isinstance(cell, int) or isinstance(cell, bool):
            return False
        if not 1 <= cell <= 9:
            return False
        return self.board[cell - 1] == EMPTY

    def _check_winner(self):
        for a, b, c in WIN_LINES:
            mark = self.board[a]
            if mark != EMPTY and mark == self.board[b] == self.board[c]:
                return "Player 1" if mark == "P1" else "Player 2"
        return None

    def _send(self, sock, msg):
        # if a send fails, that client's own thread handles the cleanup
        if sock is None:
            return
        try:
            send_msg(sock, msg)
        except OSError:
            pass

    def _send_error(self, sock, message):
        self._send(sock, {"msg_type": "ERROR", "message": message})

    def _broadcast(self, msg):
        for sock in self.players.values():
            self._send(sock, msg)

    def send_error(self, player_id, sock, message):
        with self.state_lock:
            if self.players.get(player_id) is sock:
                self._send_error(sock, message)


def reject(sock, message):
    try:
        send_msg(sock, {"msg_type": "ERROR", "message": message})
    except OSError:
        pass
    sock.close()


def handle_client(game, sock, addr):
    # worker thread for one client
    reader = MessageReader(sock)
    player_id = None
    reason = "connection closed (0-byte recv)"
    on_purpose = False
    try:
        # the first message has to be CONNECT
        msg = reader.read()
        if msg is None or msg.get("msg_type") != "CONNECT":
            reject(sock, "First message must be CONNECT.")
            return
        player_id = game.join(sock, msg.get("player_name"))
        if player_id is None:
            print(f"[SERVER] Rejected {addr[0]}:{addr[1]} (game full)")
            reject(sock, "Game is full. Try again later.")
            return
        print(f"[SERVER] {addr[0]}:{addr[1]} is {player_id}")

        while True:
            msg = reader.read()
            if msg is None:
                break  # client closed the connection

            msg_type = msg.get("msg_type")
            if msg_type == "MOVE":
                game.handle_move(player_id, sock, msg)
            elif msg_type == "DISCONNECT":
                reason = "player quit (DISCONNECT)"
                on_purpose = True
                break
            elif msg_type == "MALFORMED":
                game.send_error(player_id, sock, "Malformed message.")
            else:
                game.send_error(player_id, sock,
                                f"Unknown msg_type: {msg_type}")
    except (ConnectionResetError, BrokenPipeError) as e:
        reason = type(e).__name__
    except OSError as e:
        reason = f"socket error ({e})"
    finally:
        if player_id is not None:
            game.handle_disconnect(player_id, sock, reason, on_purpose)
        sock.close()


def grace_type(value):
    try:
        seconds = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a number")
    if seconds < 1:
        raise argparse.ArgumentTypeError("grace period must be at least 1")
    return seconds


def parse_args():
    parser = argparse.ArgumentParser(
        description="Tic-Tac-Toe game server.",
        epilog="Example: python3 server.py -p 8080")
    parser.add_argument("-p", dest="port", type=port_type, required=True,
                        metavar="PORT",
                        help="listening port (1024-65535)")
    parser.add_argument("-g", dest="grace", type=grace_type,
                        default=DEFAULT_GRACE, metavar="SECONDS",
                        help="how long to hold a dropped player's seat "
                             f"(default {DEFAULT_GRACE})")
    return parser.parse_args()


def main():
    args = parse_args()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server_sock.bind((HOST, args.port))
    except OSError as e:
        print(f"[ERROR] Could not bind to port {args.port}: {e.strerror}")
        sys.exit(1)
    server_sock.listen()
    print(f"[SERVER] Listening on {HOST}:{args.port}")

    game = GameState(args.grace)

    try:
        # main thread only accepts connections
        while True:
            conn, addr = server_sock.accept()
            print(f"[SERVER] New connection from {addr[0]}:{addr[1]}")
            worker = threading.Thread(target=handle_client,
                                      args=(game, conn, addr),
                                      daemon=True)
            worker.start()
    except KeyboardInterrupt:
        print("\n[SERVER] Shutting down.")
    finally:
        server_sock.close()


if __name__ == "__main__":
    main()
