# Phase 0 findings and 4.1.128 adapter contract

## Installed CLI

Verified on this workstation against `C:/Program Files/lceda-pro/lceda-pro.exe`, **JLCEDA Pro 4.1.128.eafc08c8**. The CLI is part of the desktop client. The client was in `HALF_OFFLINE`; `doctor` reported a matching, connected 4.1.128 local bridge while the probe session was running. `lceda-pro --help`, command help, API signatures and the results below came from that installed binary.

Confirmed commands include `open [--path --headless]`, `invoke [--session --code-file --timeout]`, `session list`, `session close --destroy`, `mode query`, `doc api`, `doc format`, and `format validate`. PowerShell doesn't capture this executable through direct `&` assignment/redirection; pipe it to `Out-String` or use `subprocess`.

## File and API observations

- `.eprj3` is a folder-based V3 project, `.epro2` a zip archive, `.eprj2` a SQLite project; `.eprj` is an older SQLite format. An `.esch2` contains multiple `DOCHEAD` documents, so the `SCH_PAGE` document must be selected by document UUID, not by filename alone.
- A schematic record line uses an outer ticket/type/id JSON object, `||`, an inner payload and `|`. Local format docs report schematic units of 10 mil. `.eprj3` files are two-way synchronized by the editor; programmatic writes in this SDK go through editor Source APIs.
- Source operations have an explicit `{projectId, schematicName, pageName}` identity. `SCH_SourcePrimitiveComponent.add`, `get`, `update`, `replace`, `remove`; `SCH_SourcePin.getGeometry`; `SCH_SourcePrimitiveWire.add`; `SCH_SourceDocument.waitForPersistReady` and `SCH_Document.waitForAllDocsConsistent` were queried on this installation.
- `LIB_Device.getByLcscIds` returned real C21190, C2286 and C72038 device/symbol/footprint data from the system library. A C21190 resistor was placed on a separate validation project and read back. Its native object changed from R901 to R902 through Source `update`, retaining native Unique ID, symbol binding, coordinates and both pin identities.
- `SCH_SourcePrimitiveComponent.update` can update `designator`, x/y/rotation/mirror by primitive ID. The installed API has no single atomic batch-reassign-designator endpoint. The SDK simulates atomic swaps by preflighting the full plan, staging all changed references, applying destinations, waiting for persistence and rolling back originals on any failure.
- Wire group topology is explicit: `WIRE`, `LINE.lineGroup`, net names and pins. A coordinate crossing alone does not imply connectivity. `SCH_SourcePin.getGeometry` returns pin IDs, numbers/names, coordinates, side, length, direction and the symbol body bounding box.
- The built-in project template includes a default board schematic and an unboarded schematic. Both can be present in the project tree and both page UUIDs must be mapped to their parent schematic before reading source files.
- A blank editor session can create and open a project and its default page. `lceda-pro open --path <folder-project.eprj3> --headless true` creates a session, but the 4.1.128 session may leave the editor data layer `notLoaded`; `DMT_Project.openProject` then returned `false` in the test. Source API use requires an actually loaded target project. The SDK reuses a matching live session by project UUID and reports this precondition when only an unloaded window is available.
- Test 02 archive reopen was retested from an extracted `project.zip` in fresh CLI sessions. Headless mode remained `notLoaded` on two attempts; visible mode was inconsistent (one `ready`, two `notLoaded` over three attempts). `openProject` returned `false` in all attempts. Treat clean-session ZIP reopen as intermittent on this editor build; the generated live-session project passed netlist, DRC, source validation and export.
- Folder projects may contain `ATTR` tombstones encoded with an empty payload (`|||`). The final record with the same type and ID determines whether the property is present; treating the empty record as JSON is invalid.
- A real disposable project passed `Project.create`, device placement, identity marker readback, idempotent add after a ref change, renumber swap, move, undo/redo, lock/reopen, geometry Patch, orthogonal wiring with stable pin links, DRC, SVG and PNG render. A direct Source update outside the SDK edit path simulated an external ref change; `refresh()` kept the stable and pin IDs. The created CLI session was closed on exit.
- A separate run deliberately sent a stale target occupancy list to the bridge. The second final update returned `DUPLICATE_DESIGNATOR` after a move and the first final update, and the bridge restored and read back both original designators and the original pose. This is rollback via Source updates; it is not an EDA-native transaction and cannot guarantee recovery after process termination or concurrent GUI writes.

## Adapter scope

`schematic/native.js` contains only calls verified against the 4.1.128 `doc api` output. It checks Source envelopes and inspects domain results. `NativeAdapter` uses `--code-file -` and stdin, avoiding inline-command line-size limits. It closes only the CLI session it created.

The built-in file-format validator is available for any complete `.esch2` source stream, but the supported editor workflow is Source API write -> `waitForPersistReady` for disk -> (when needed) `waitForAllDocsConsistent` for canvas-dependent DRC/netlist/render reads. They are independent barriers.

- Test 02: co-locating a component pin with a Ground flag pin triggered `OVERLAPPIN` and left the pin disconnected. A short orthogonal wire between them made the EDA netlist match. `Page.ground()` now writes this stub and attaches a downward flag at its far end.
- Test 02: moving the nine already placed parts as a batch before wiring preserved the pin membership and the Source readback of footprint references, but the canvas DRC reported `MISSDEVICE` and `MISSFOOTPRINT` for each moved part. The revised generation workflow plans the compact coordinates from real library geometry and places each part directly at its final anchor. Canvas behavior for that move path remains an open incremental-editing issue.

## Reproducing the checks

- `python -m unittest discover -s tests -v`: 21 tests passed.
- `python -m tools.smoke_eda`: created a `SchematicSDK-Smoke-<timestamp>` project in the configured EDA project directory and produced `preview.svg` (7,364 bytes) and `preview.png` (25,312 bytes).
- `build.ps1` built `dist/schematic.exe`; the packaged `inspect --ir` exported valid UTF-8 JSON for the previously opened Phase0 project (two pages, R902, and two pins). `uv build --wheel` produced `dist/schematic_sdk-0.1.0-py3-none-any.whl`.
