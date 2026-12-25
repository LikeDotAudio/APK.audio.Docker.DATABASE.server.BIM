# Manual: DATABASE.server.BIM

This manual is in Simplified Technical English (ASD-STE100).

## Purpose

This server is the one place where a device type lives. It serves the BIM library: one part for each device model. It also holds the bench: each device, terminal and connection.

## Before you start

- You need Docker with Compose, or Python 3 for a run by hand.
- Get the submodule `SRC/library`. The server reads the parts from it.
- The gateway asks for the bench credential on each write. Get it from the administrator.

## Start the server

With the portal (the usual way), do these steps.

1. Go to the APK.audio root folder.
2. Run `docker compose -f 'PODS/POD.databus/DATABUS.Broker.MQTT/Docker/docker-compose.portal-broker.yml' up -d bim gateway`.

Alone, do this step.

1. Run `docker compose -f 'PODS/POD.database/DATABASE.server.BIM/Docker/docker-compose.yml' up -d --build`.

By hand, without Docker, do these steps.

1. Go to the folder `SRC`.
2. Run `python3 -m bim.server --library library --port 8150`.
3. Open `http://127.0.0.1:8160/library`.

The bus is optional. Set `APK_BIM_BROKER` to read the panels from the bus.

## Use the library app

The library app is at `http://<host>:8160/library`. The app only reads data.

1. Type a model, maker or name in the search box.
2. Select a lens in the top bar: Part, Catalog, Collection, Blocks, Table, Cards, Connectors, Rack, Compare or Data quality.
3. Use **Filters** to narrow the result.
4. Use **CSV (whole result)** in the Table lens to download the result.

![Catalog lens for the Audio category](../%F0%9F%93%B8Shots/catalog.png)

*The Catalog lens, category Audio.*

![Table lens with a search](../%F0%9F%93%B8Shots/table.png)

*The Table lens with the search text "core".*

The screen has these areas.

| Area | Function |
|---|---|
| Top bar | the lenses; the last four are not available yet and show as dim |
| Search bar | search text, filters and page arrows |
| Left rail (Part lens) | categories and makers, with part counts |
| Result area | the parts, as the selected lens draws them |

The word "seeded" marks data that nobody has verified.

## Change a part

1. Open the BIM Store or the Device editor.
2. Edit the part.
3. Select **Save to Library**.

The server writes the JSON file and the IFC file together.

## Add a part to a drawing

1. In an editor, select **Library**.
2. Search for the part.
3. Select the part.

The editor gets the part and its BIM reference.

## Look at the bench

1. Request `GET /api/bim/instances` for the discovered devices.
2. Request `GET /api/bim/bench` for the devices, terminals and connections.
3. Request `GET /api/bim/rollup` for load, heat and weight.
4. Request `GET /api/bim/cobie?rig=bench` for the COBie 2.4 workbook.

## Run the tests

1. Run `SRC/tests/run.sh`.

The script makes two virtual environments and installs pinned packages. A test that skips for lack of a tool is a failure.

## Troubleshooting

| Problem | Cause | Action |
|---|---|---|
| `GET /library/` shows no parts | The `SRC/library` submodule is empty | Run `git submodule update --init SRC/library` |
| A write gets error 405 on 8160 | The app is read-only | Write through the gateway to 8150 |
| A write is refused by the gateway | No bench credential | Give the bench credential |
| `GET /api/bim/cobie` gets 503 | The worker is off or not reachable | Start the `ifcfm` service, or check `APK_BIM_IFCFM` |
| A part has no `panel` | No device of that model is on the bus | Set `APK_BIM_BROKER` and connect the device |
| Instances are empty | `APK_BIM_DISCOVERY` is empty | Set it to the Discovery Engine roster URL |
| Save fails with `save_failed` | The IFC file cannot be built | Read the message and correct the part |

## Limits

- The server has no login. Only the gateway protects writes.

CAUTION: Do not publish port 8150. It gives write access without a password.

- One request body can be 4 MB at most.
- The library app has no write routes.
- A stub part does not show in the app unless you search for `stage=stub`.
