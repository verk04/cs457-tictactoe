# Protocol Blueprint

## Framing Rule

Every message is a JSON object, ending with a newline character, \n. As the server receives data from players, it will add data into a buffer, waiting for a \n before processing. Once the new line is found, everything before it is treated as a message, and everything after it is a new message.

Wire stream example (two messages sent back-to-back):

```
{"msg_type":"CONNECT"}\n{"msg_type":"MOVE","player_id":"Player 1","cell":5}\n
```

Without the \n separating them, the server would see one unbroken blob of text and wouldn't know where the first message ends and the second begins.

## Message Types

### CONNECT (Client to Server)

`player_name` is optional. If a player gets disconnected, the server uses it to match them back to their seat. Without it, the server gives the returning player the open seat.

```json
{
  "msg_type": "CONNECT",
  "player_name": "andrew"
}
```

### LOBBY_WAIT (Server to Client)

```json
{
  "msg_type": "LOBBY_WAIT",
  "message": "Waiting for opponent..."
}
```

### GAME_START (Server to Both Clients)

Sent at the start of every round. `player_id` tells each client which player it is.

```json
{
  "msg_type": "GAME_START",
  "first_turn": "Player 1",
  "player_id": "Player 2"
}
```

### MOVE (Client to Server)

```json
{
  "msg_type": "MOVE",
  "player_id": "Player 1",
  "cell": 5
}
```

### STATE_UPDATE (Server to Both Clients)

`active_player` is null when the move ended the round.

```json
{
  "msg_type": "STATE_UPDATE",
  "board": ["-", "P1", "-", "-", "-", "-", "-", "-", "-"],
  "active_player": "Player 2"
}
```

### ERROR (Server to Client)

```json
{
  "msg_type": "ERROR",
  "message": "It is not your turn."
}
```

### DISCONNECT (Client to Server)

Sent when a player types q. This counts as quitting on purpose, so the other player wins right away.

```json
{
  "msg_type": "DISCONNECT",
  "player_id": "Player 1"
}
```

### GAME_OVER (Server to Client(s))

`match_over` is false when a round ends normally and the next round starts with the same players. It is true when the match is over because a player quit or did not reconnect in time, and the server closes the connection after sending it.

```json
{
  "msg_type": "GAME_OVER",
  "result": "Player 2 wins - opponent disconnected",
  "scores": {"Player 1": 0, "Player 2": 1, "draws": 0},
  "match_over": true
}
```

## Reconnection Messages (added in Sprint 5)

### OPPONENT_DISCONNECTED (Server to Client)

Sent to the player still connected when the other player drops without sending DISCONNECT.

```json
{
  "msg_type": "OPPONENT_DISCONNECTED",
  "player_id": "Player 1",
  "grace_seconds": 60
}
```

### STATE_RESUME (Server to Reconnecting Client)

Sent to a player who reconnects within the grace period. It has everything needed to pick the game back up.

```json
{
  "msg_type": "STATE_RESUME",
  "player_id": "Player 1",
  "board": ["P2", "-", "-", "-", "P1", "-", "-", "-", "-"],
  "active_player": "Player 2",
  "scores": {"Player 1": 0, "Player 2": 1, "draws": 0}
}
```

### OPPONENT_RECONNECTED (Server to Other Client)

Sent to the player who stayed connected, with the same board, turn, and scores so both screens match.

```json
{
  "msg_type": "OPPONENT_RECONNECTED",
  "player_id": "Player 1",
  "board": ["P2", "-", "-", "-", "P1", "-", "-", "-", "-"],
  "active_player": "Player 2",
  "scores": {"Player 1": 0, "Player 2": 1, "draws": 0}
}
```
