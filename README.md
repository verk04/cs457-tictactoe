# CS 457 Tic-Tac-Toe

Andrew Verkhovoy, CS 457 Computer Networks

A two player tic-tac-toe game that runs in the terminal. The server is multi-threaded and keeps the game state. Clients connect over TCP and find the server by DNS name. Messages are newline-delimited JSON. If a player drops mid-game, the server holds their seat so they can reconnect and keep playing.

The network runs in Cisco Modeling Labs: one router (R1) connects two client subnets and the server subnet, and also acts as the DHCP and DNS server.

## Requirements

- Python 3.8 or newer
- Standard library only, nothing to pip install

On the Alpine nodes in CML:

```
apk update
apk add python3 git
```

## Running

Start the server:

```
python3 server.py -p 8080
```

Start a client (one per player):

```
python3 client.py -i server.verkhovoy.edu -p 8080
```

For a local test, use `-i localhost` and run the server and two clients in three terminals.

When it's your turn, type a cell number 1-9. Type q to quit, which forfeits the match.

### Reconnecting

If a client is closed or loses connection mid-game, run the same client command again within 60 seconds. If you joined with `-n NAME`, you have to use the same name to get your seat back, so nobody else can take it. The server sends back the board, scores, and whose turn it is, and the game continues. If the player doesn't come back in time, the other player wins.

## CLI Flags

Server:

| Flag | Required | Description |
|---|---|---|
| -h | no | Show help |
| -p PORT | yes | Port to listen on (1024-65535). Binds to 0.0.0.0 |
| -g SECONDS | no | Reconnect grace period, default 60 |

Client:

| Flag | Required | Description |
|---|---|---|
| -h | no | Show help |
| -i SERVER_HOSTNAME | yes | Server DNS name or IP |
| -p PORT | yes | Server port (1024-65535) |
| -n NAME | no | Player alias, used to match you back to your seat when reconnecting |

## Repository Layout

| File | What it is |
|---|---|
| server.py | Game server |
| client.py | Game client |
| protocol.py | Shared code for message framing and port checking |
| sprint_0_sow.md | Statement of work |
| sprint_1_protocol.md | Message formats and framing |
| sprint_1_fsm.md | Game state machine |
| sprint_2_concurrency.md | Server concurrency design |
| sprint3_execution_log.md | Sprint 3 local gameplay log |
| sprint_4_topology.yaml | CML topology export |
| sprint_4_network_report.md | Sprint 4 network verification |
| sprint_4_dns_lookup.pcap | Sprint 4 DNS capture |
| sprint_5_report.md | Sprint 5 impairment testing, reconnection, and retrospective |
| sprint_5_degraded_network.pcap | Sprint 5 capture under link impairment |
| sprint_5_video_walkthrough.mp4 | Video walkthrough |
