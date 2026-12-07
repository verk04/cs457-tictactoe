# Sprint 5 Report

Andrew Verkhovoy, CS 457
Server domain: `server.verkhovoy.edu`

# Part A: Impairment and Reconnection Testing

## CML Link Condition

Impairment applied to the link between AV-R1 Gi0/3 and AV-Server eth0, so all game traffic between both clients and the server goes through it.

- Latency: 150 ms
- Jitter: 20 ms
- Packet loss: 8%

![CML link condition](sprint_5_images/link_condition.png)

## Wireshark Analysis (sprint_5_degraded_network.pcap)

Captured on the same link while two clients played 3 rounds on port 8080, including a disconnect and reconnect. The capture has 196 packets, with 6 TCP retransmissions and 1 duplicate ACK.

### TCP Retransmissions

Filter: `tcp.analysis.retransmission`

![Retransmissions](sprint_5_images/retransmissions.png)

All 6 retransmissions were from the server (192.168.20.100) to a client. These are game messages that were dropped by the 8% loss on the link, so the server's TCP sent them again after not getting an ACK. The game itself didn't notice, since TCP handles resending underneath the application.

### Duplicate ACKs and Out-of-Order Segments

Filter: `tcp.analysis.duplicate_ack || tcp.analysis.out_of_order || tcp.analysis.lost_segment`

![Duplicate ACKs](sprint_5_images/dup_acks.png)

Frames 24 to 27 show a lost packet and how TCP recovered:

- The server sent Client 2 a GAME_START and then a STATE_UPDATE. The GAME_START was dropped, so frame 24 (the STATE_UPDATE) is marked as coming after a segment that was never captured.
- Frame 25 is a duplicate ACK from Client 2. It repeats the same ACK number as frame 17, meaning it's still waiting on the missing data, and its SACK block tells the server it already got the STATE_UPDATE.
- Frame 26 is the server re-sending the missing GAME_START, which arrives out of order after the STATE_UPDATE.
- Frame 27 is Client 2 ACKing both messages at once. Since the protocol is newline framed, the client reads both messages in the right order once the gap is filled.

### Delays and Timeouts

Filter: `tcp.port == 8080`, with the Delta time column showing.

![Delays](sprint_5_images/delay.png)

Normal round trips (from a message to its ACK) were about 137 to 175 ms, which matches the 150 ms latency plus 20 ms jitter. The average over all 73 message/ACK pairs was 254 ms because of the retransmissions.

Frames 59 to 66 show a retransmission timeout. The server sent a STATE_UPDATE to Client 2 at 16:07:55.32 (frame 59), and it was lost. With no ACK, the server re-sent it at 16:07:57.35 (frame 62), about 2 seconds later. That was lost too, so it waited longer, 2.6 seconds, and sent it again at 16:07:59.96 (frame 65). This shows TCP backing off its retransmission timer. Client 2 finally ACKed it at 16:08:00.11 (frame 66), 4.8 seconds after the first send. In the game, this just showed up as a few seconds of lag before Client 2's board updated.

## Disconnect and Reconnect Logs

Played under the same link impairment. In round 3, while it was Player 1's turn, Client 1 was closed with Ctrl+C. Client 1 then ran the same command again within the 60 second grace period.

### Server

When Client 1 dropped, the server marked Player 1 as TEMPORARILY_DISCONNECTED and kept the board, turn, and scores (1 to 1). When Client 1 reconnected, the server put the new socket in Player 1's seat and the game kept going.

```
AV-Server:~/cs457-tictactoe# python3 server.py -p 8080
[SERVER] Listening on 0.0.0.0:8080
[FSM] INIT -> WAITING_FOR_PLAYERS
[SERVER] New connection from 192.168.10.2:50086
[SERVER] Player 1 joined (alias: Player 1)
[SERVER] 192.168.10.2:50086 is Player 1
[SERVER] New connection from 192.168.11.2:40744
[SERVER] Player 2 joined (alias: Player 2)
[FSM] WAITING_FOR_PLAYERS -> GAME_START
[FSM] GAME_START -> PLAYER_TURN
[SERVER] 192.168.11.2:40744 is Player 2
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 5
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 2
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 1
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 9
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 3
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 7
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 4
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 8
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> GAME_OVER
[SERVER] Round over: Player 1 wins
[FSM] GAME_OVER -> GAME_START
[FSM] GAME_START -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 5
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 2
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 6
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 3
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 7
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 1
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> GAME_OVER
[SERVER] Round over: Player 2 wins
[FSM] GAME_OVER -> GAME_START
[FSM] GAME_START -> PLAYER_TURN
[SERVER] Player 1 connection lost: connection closed (0-byte recv)
[SERVER] Player 1 marked TEMPORARILY_DISCONNECTED, holding game state for 60s
[SERVER] Saved state: board=['-', '-', '-', '-', '-', '-', '-', '-', '-'] active_player=Player 1 scores={'Player 1': 1, 'Player 2': 1, 'draws': 0}
[SERVER] New connection from 192.168.10.2:39310
[SERVER] Player 1 reconnected, re-attached new socket
[SERVER] 192.168.10.2:39310 is Player 1
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 1
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 5
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 2
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 2 placed P2 in cell 6
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> PLAYER_TURN
[FSM] PLAYER_TURN -> EVALUATE_MOVE
[SERVER] Player 1 placed P1 in cell 3
[FSM] EVALUATE_MOVE -> CHECK_WIN_DRAW
[FSM] CHECK_WIN_DRAW -> GAME_OVER
[SERVER] Round over: Player 1 wins
[FSM] GAME_OVER -> GAME_START
[FSM] GAME_START -> PLAYER_TURN
```

Ctrl+C closes the client's socket normally, so the server sees it as a 0-byte recv. In an earlier test run, a drop showed up as a ConnectionResetError instead, and the server handled it the same way:

```
[SERVER] Player 2 connection lost: connection closed (0-byte recv)
[SERVER] Player 2 marked TEMPORARILY_DISCONNECTED, holding game state for 60s
[SERVER] Saved state: board=['-', '-', '-', '-', '-', '-', '-', '-', '-'] active_player=Player 1 scores={'Player 1': 0, 'Player 2': 0, 'draws': 0}
[SERVER] Player 1 connection lost: ConnectionResetError
[SERVER] Player 1 marked TEMPORARILY_DISCONNECTED, holding game state for 60s
[SERVER] Saved state: board=['-', '-', '-', '-', '-', '-', '-', '-', '-'] active_player=Player 1 scores={'Player 1': 0, 'Player 2': 0, 'draws': 0}
```

### Client 1 (dropped and reconnected)

Starting from round 3:

```
========== Game Start ==========
You are Player 1 (X).
Player 1 goes first.

 1 | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

>>> Your Turn (X)
Your move (1-9, or q to quit): ^C
Disconnected. Run the same command again within the grace period to rejoin.
AV-Client1:~/cs457-tictactoe# python3 client.py -i server.verkhovoy.edu -p 8080
Resolved server.verkhovoy.edu -> 192.168.20.100
Connected to 192.168.20.100:8080

========== Game Resumed ==========
You are Player 1 (X).
Score -> Player 1 (X): 1  |  Player 2 (O): 1  |  Draws: 0

 1 | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

>>> Your Turn (X)
Your move (1-9, or q to quit): 1

 X | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

Waiting for Player 2...

 X | 2 | 3 
---+---+---
 4 | O | 6 
---+---+---
 7 | 8 | 9 

>>> Your Turn (X)
Your move (1-9, or q to quit): 2

 X | X | 3 
---+---+---
 4 | O | 6 
---+---+---
 7 | 8 | 9 

Waiting for Player 2...

 X | X | 3 
---+---+---
 4 | O | O 
---+---+---
 7 | 8 | 9 

>>> Your Turn (X)
Your move (1-9, or q to quit): 3

 X | X | X 
---+---+---
 4 | O | O 
---+---+---
 7 | 8 | 9 


========== Game Over ==========
Player 1 wins
Score -> Player 1 (X): 2  |  Player 2 (O): 1  |  Draws: 0
Starting next round...
```

The resumed game has the same scores (1 to 1) and the same turn (Player 1) as when it dropped, and the score went to 2 to 1 after the round finished, so nothing was lost.

### Client 2 (stayed connected)

Starting from round 3:

```
========== Game Start ==========
You are Player 2 (O).
Player 1 goes first.

 1 | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

Waiting for Player 1...

[INFO] Player 1 disconnected. Waiting up to 60s for them to reconnect...

[INFO] Player 1 reconnected. Game continues.
Score -> Player 1 (X): 1  |  Player 2 (O): 1  |  Draws: 0

 1 | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

Waiting for Player 1...

 X | 2 | 3 
---+---+---
 4 | 5 | 6 
---+---+---
 7 | 8 | 9 

>>> Your Turn (O)
Your move (1-9, or q to quit): 5

 X | 2 | 3 
---+---+---
 4 | O | 6 
---+---+---
 7 | 8 | 9 

Waiting for Player 1...

 X | X | 3 
---+---+---
 4 | O | 6 
---+---+---
 7 | 8 | 9 

>>> Your Turn (O)
Your move (1-9, or q to quit): 6

 X | X | 3 
---+---+---
 4 | O | O 
---+---+---
 7 | 8 | 9 

Waiting for Player 1...

 X | X | X 
---+---+---
 4 | O | O 
---+---+---
 7 | 8 | 9 


========== Game Over ==========
Player 1 wins
Score -> Player 1 (X): 2  |  Player 2 (O): 1  |  Draws: 0
Starting next round...
```

# Part B: Architecture and Retrospective

## Concurrency Model: Threads

I went with threads. The main thread just accepts connections, and every client gets its own thread that sits in a loop reading messages from that client. All the game stuff (board, turn, scores, who's connected) is in one object with one lock around it.

I picked threads over selectors because the game only has 2 players, so having a thread for each one isn't a big deal. It also made the code a lot easier to write. Each thread just reads a message, handles it, and repeats. With selectors I would've had to deal with non-blocking sockets and keep track of every client in one big loop. And since each client has its own thread, one player taking forever to move doesn't hold up the other player or the server.

## Trade-offs

Resource overhead: threads use more memory than selectors since each one has its own stack. With 2 players that doesn't matter, but it would with a lot of clients.

Context switching: the OS has to switch between the threads. Selectors don't have this since everything runs on one thread. Again, with this few threads it's not noticeable.

Synchronization: threads need a lock because more than one thread can touch the game at the same time. I used one `threading.Lock` for everything. A move gets checked and applied while holding the lock, so two players can't both take the same cell or both think it's their turn. Updates also get sent while holding the lock, so both clients get them in the same order. Using only one lock means I don't have to worry about deadlocks. Selectors wouldn't need a lock at all since only one thing runs at a time.

State isolation: each thread only reads from its own client's socket, but the game state is shared, so all of it has to go through the lock. With selectors everything is in one loop, so nothing can change in the middle of handling a message.

Scalability: threads are fine for a few players but wouldn't scale well to thousands of clients. Selectors would be better for that. For a 2 player game it doesn't matter.

## Libraries Used

Everything is from the Python standard library, so there was nothing extra to install on the CML nodes.

| Library | What I used it for |
|---|---|
| socket | TCP sockets and `gethostbyname()` for the DNS lookup. It only does IPv4 lookups, which matches the A record on R1 |
| threading | A thread per client, the lock around the game state, and a `Timer` for the 60 second reconnect window |
| json | Turning messages into JSON and back. JSON is easy to read in Wireshark, which helped with debugging |
| argparse | The `-h`, `-i`, `-p`, `-n`, and `-g` flags. It makes the help text and error messages, and checks the port range |
| random | Picking who goes first, like the FSM says |
| sys | Exiting with code 1 when DNS fails or the port can't be used |

## Retrospective

### What went right

- Designing the protocol and FSM first made the code easier. I could check every message against the blueprint and every state change against the FSM.
- Newline-delimited JSON worked well. It handled messages being split or combined by TCP, and it's readable in Wireshark.
- Keeping the server authoritative meant the clients just display what the server says. The client never decides whose turn it is or who won, so they can't get out of sync.
- The CML network worked on the first try once the interfaces were connected to the right ports. DHCP, DNS, and routing all worked from one router.
- Reconnection fit into the existing design without a rewrite. The game state was already all in one place behind one lock, so holding it during a disconnect was mostly a matter of not deleting it.

### What could be improved

- My Sprint 2 design used X/O and row/col, but my Sprint 1 protocol used Player 1/Player 2 and cell numbers 1-9. I had to rewrite the code partway through Sprint 3 to match Sprint 1. I should have checked my earlier docs before starting.
- The client blocks on `input()` while it's the player's turn, so if the opponent disconnects during that time the notice doesn't show until after the move is entered. Reading the socket and keyboard at the same time (with a second thread or selectors) would fix that.
- If a player uses an alias (`-n`), only that alias can reclaim their seat. If they don't use one, anyone who connects without an alias could take the dropped seat. A real version would give each player a session token so this couldn't happen.
- Scores only live in server memory, so they're lost if the server restarts. Saving them to a file would fix that.
- Possible additions: support more than one game at a time, a spectator mode, and a timeout for players who stay connected but never make a move.
