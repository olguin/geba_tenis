# GEBA tennis booking CLI

This script checks court availability for a 90-minute slot and then books an
available court. It uses only Python's standard library.

To check availability without ever constructing or sending a reservation POST,
use `canchas.py`:

```bash
./canchas.py --date 2026-09-12 --start 0830
```

If `--start` is omitted, it checks the default `1500,1530,1600` block. Explicit
slots are also accepted:

```bash
./canchas.py --date 2026-09-12 --slots 0830,0900,0930
```

## Usage

The captured session token is used by default. To override it without leaving a
new token in your shell history, use the environment:

```bash
export GEBA_TOKEN='your-current-token'
python3 geba_tennis.py --date 2026-09-12 --dry-run
```

You can also override it directly with `--token NEW_TOKEN`.

The default start is 15:00, producing:

```text
horarios=1500,1530,1600
```

Override the start time:

```bash
python3 geba_tennis.py --date 2026-09-12 --start 0830 --dry-run
```

Or pass the slots explicitly:

```bash
python3 geba_tennis.py --date 2026-09-12 \
  --slots 0830,0900,0930 --dry-run
```

Set the minimum displayed court number with `cancha=NUMBER`. For example, this starts
with court 3 if it is free; otherwise it starts with the next available court
above 3:

```bash
python3 geba_tennis.py --date 2026-09-12 cancha=3 --dry-run
```

`--cancha=3` and `--court=3` are also accepted.

Remove `--dry-run` to send the real reservation POST. If `--court` is omitted,
the script selects the first available court returned by the API:

```bash
python3 geba_tennis.py --date 2026-09-12 --start 1500
```

Retries are disabled by default. Add `--retry` to try up to three available
courts. The second court is attempted only when the first POST receives an
explicit non-success response, and likewise for the third. When `--cancha` is
set, fallback courts always have higher displayed numbers:

```bash
python3 geba_tennis.py --date 2026-09-12 --start 1500 cancha=3 --retry
```

The script deliberately does not try another court after a timeout, connection
failure, or unreadable response, because the server might have created the first
reservation before the connection failed.

Optionally replace the three default players by supplying exactly three names:

```bash
./geba_tennis.py --date 2026-09-12 --start 0830 cancha=3 --retry \
  players="Ana Pérez, Juan Carlos Gómez, María Laura López"
```

Each name may contain multiple first names, but the three players must be
separated by commas and every entry must contain at least two words. Before
checking or booking a court, the script searches each name through
`/api/v1/usuarios/reservas/`. Every search must return exactly one result; zero
or multiple matches stop the script without sending a booking POST. The returned
`id`, `nombre`, `avatar`, and `avatar_min` values are placed in `jugadores`.

The same dynamic-player flow can be inspected safely with `--dry-run`; the
player-search and availability GETs run, but the booking POST does not.

If the three player IDs are already known, use `player_reales=` with the format
`ID:Full Name,ID:Full Name,ID:Full Name`:

```bash
./geba_tennis.py --date 2026-09-12 --start 0830 cancha=3 --retry \
  player_reales="5786:Mariano Barbieri,8614:Joaquín Ordoñez,1313:Daniel Sher"
```

This form does not execute player-search requests. It places the supplied IDs
and names directly in `jugadores`, with both `avatar` and `avatar_min` set to
`null`. `players=` and `player_reales=` cannot be used together.

The captured token, client key, and user ID are defaults. They can be overridden
with `--token`, `--client-key`, `--user-id`, `GEBA_TOKEN`, `GEBA_CLIENT_KEY`,
and `GEBA_USER_ID`. Command-line arguments take precedence over environment
variables, which take precedence over the captured defaults.

Run the local tests without making network requests:

```bash
python3 -m unittest -v
```

## Search for players

`search_player.py` performs only the player-search GET. The captured token,
secret/client key, and user ID are its defaults:

```bash
./search_player.py name="mariano barbieri"
```

This produces a URL ending in:

```text
/api/v1/usuarios/reservas/?qpage=0&buscar=mariano%20barbieri
```

Override the credentials when needed:

```bash
./search_player.py name="mariano barbieri" \
  --secret-key NEW_SECRET_KEY --token NEW_TOKEN
```

The equivalent `--name "mariano barbieri"` and `--client-key` forms are also
supported.
