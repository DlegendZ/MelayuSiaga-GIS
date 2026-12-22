# QGIS demo: the Ciliwung corridor ranking with the plugin

This script shows the final output, 105 RW in 10 kelurahan ranked by `final_score`, being made
inside QGIS by the KM Flood Priority plugin. The demo takes about 10 minutes:

1. Run the plugin for one kelurahan in its dialog.
2. Run the whole corridor, all 10 kelurahan, as a batch of the same dialog.
3. Explain the map.

The plugin produces the same ranking as the scripts. On 2026-12-15 a headless replay of
`corridor_pipeline.batch`, run the way the batch dialog runs it, matched all 105 RW of
`data/corridor/corridor_results.csv` (class, `final_score` and rank). So did **Run whole
corridor** on the same day and the batch-then-merge route on 2026-12-14.

## Prepare once, before the demo

Do this on the demo laptop, in PowerShell in the project folder.

1. **Prepare the data.** The plugin starts from each kelurahan's `inputs.gpkg`, events,
   sources and factor table. If `data\corridor\<kelurahan>\processed\factors.csv` does not
   exist yet, follow steps 1 to 5 of [REPRODUCE_CORRIDOR](REPRODUCE_CORRIDOR.md), or copy the
   group's prepared `data\corridor` folder.
2. **Build the plugin ZIP and the batch file:**

   ```powershell
   $py = "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat"
   & $py scripts/package_plugin.py --overwrite
   & $py scripts/make_demo_batch.py
   ```

   This writes `dist\km_flood_priority-1.2.0.zip` and `data\demo\ciliwung.gpkg`, the Kali
   Ciliwung line from the OpenStreetMap snapshot. It also writes `corridor_pipeline.batch` for
   part 2, and `corridor_merge.batch` for the Merge algorithm.
   The batch file holds one row per kelurahan with that kelurahan's full file paths, so it only
   works on the laptop where you made it.
3. **Install the plugin in QGIS 3.44.** If an older KM Flood Priority is installed, uninstall
   it and restart QGIS first. Then open **Plugins → Manage and Install Plugins → Install from
   ZIP**, pick `dist\km_flood_priority-1.2.0.zip` and click **Install Plugin**.
4. **Check the toolbox.** Open **Processing → Toolbox** (Ctrl+Alt+T) and expand
   **KM Flood Priority**. It should list seven algorithms, including
   **4. Corridor → Run whole corridor (every kelurahan, then merge)**. If you see fewer, the
   old version is still loaded, so close QGIS completely and open it again.
5. **Start empty.** Start the demo from a new, empty project. Part 2 adds the OpenStreetMap
   world map by itself, so the laptop needs internet. For part 1, you can add it from the
   **Browser** panel under **XYZ Tiles → OpenStreetMap**.

## Part 1. One kelurahan in the dialog (2 minutes)

This shows what the plugin does for a single kelurahan.

1. In the toolbox, double-click **0. Pipeline → Run full recorded-event verification
   pipeline**.
2. Fill in the fields for Kampung Melayu as in
   [REPRODUCE_CORRIDOR → Run one kelurahan in the plugin dialog](REPRODUCE_CORRIDOR.md#run-one-kelurahan-in-the-plugin-dialog).
   Save the result to `data\demo\part1_kampung_melayu.gpkg`.
3. Click **Run**. It takes about 2 seconds and loads `rw_priority`, styled by class.
4. Open the attribute table of `rw_priority`. RW 04 has `priority_class` HIGH, 16 episodes and
   `final_score` 0.998.

**Say:** the plugin turns the PPID flood records into a class per RW, then adds the
OpenStreetMap flood-prone share and the low-ground share into one `final_score`.

## Part 2. The whole corridor as a batch (2 minutes)

1. Open **Plugins → KM Flood Priority → Run full pipeline…**. The same dialog as in part 1
   opens.
2. Click **Run as Batch Process…** at the bottom of the dialog. Click **Open** (the folder
   icon) and pick `data\demo\corridor_pipeline.batch`. Ten rows appear, one per kelurahan.
3. Scroll right to the last columns. Every row has the same
   **River line to draw on the corridor map** (`data\demo\ciliwung.gpkg`), the same
   **Corridor map to add this kelurahan to** (`data\demo\corridor_map.gpkg`) and a ticked
   **Show the OpenStreetMap world map under the corridor map**.
4. Make sure **Load layers on completion** at the bottom is ticked. QGIS remembers the last
   choice, so tick it again if it is empty.
5. Click **Run**. Each row runs the pipeline for one kelurahan, writes its own GeoPackage to
   `data\demo`, adds its RW to `corridor_map.gpkg` and ranks every RW in that file again. The
   log of the last row ends with
   `Corridor map: 105 RW from 10 kelurahan (…); rank 1 is KAMPUNG MELAYU RW 4 (0.998)`.
   The whole batch takes about 50 seconds.

Three layers load: the ranking, the river and the OpenStreetMap world map underneath. The
ranking and the river refresh after every row and the map window follows them, so the map
grows from one kelurahan to ten while the batch runs. The world map loads once and stays at
the bottom of the Layers panel. Zoom out to see Jakarta, Java or the whole world around the
corridor.

**Say:** this runs the same pipeline as in part 1 once per kelurahan, then ranks all 105 RW
together by `final_score`.

The layer `corridor_priority` loads in the **final_score** style, the same map as figure F5
in the brief. Its colour scale shows under the layer in the **Layers** panel, from pale yellow
(0) to dark red (1) in ten steps. A red outline marks each HIGH RW, an orange outline marks
each MEDIUM RW, and the top 13 corridor ranks carry a number. The **Kali Ciliwung** loads on
top as a bold blue line with a white edge, labelled along its course. Right-click
`corridor_priority` and choose **Zoom to Layer**.

**Say:** all 10 HIGH RW and 7 of the 8 MEDIUM RW touch the river. Only Gedong RW 10 lies away
from it, about 700 m east.

To show the per-kelurahan classes instead, right-click the layer and choose
**Styles → priority class**. That gives red HIGH, orange MEDIUM and hatched grey NO_RECORD,
labelled with the RW and its episode count. **Styles → final_score** switches back.

`corridor_map.gpkg` carries both layers and their styles, so dragging it into any QGIS project
shows the same map. Running a row again replaces that kelurahan instead of adding it twice.
To start an empty map, for example after changing a weight, delete `corridor_map.gpkg` first.

### Alternative: one dialog

In the toolbox, double-click **4. Corridor → Run whole corridor (every kelurahan, then
merge)**. Pick `data\corridor` as the data folder, `data\demo\ciliwung.gpkg` as the river and
`data\demo` as the results folder, save **Corridor ranking** to
`data\demo\corridor_priority.gpkg` and click **Run**. It gives the same 105 RW ranking and
the same two styled layers in about 40 seconds.

## Part 3. Explain the result (3 minutes)

With the **final_score** style on, open the attribute table of `corridor_priority` and sort
by `corridor_rank`.

| Rank | RW | Class | `final_score` |
|---|---|---|---|
| 1 | Kampung Melayu RW 04 | HIGH | 0.998 |
| 2 | Cililitan RW 07 | HIGH | 0.982 |
| 3 | Bidara Cina RW 07 | HIGH | 0.978 |
| 4 | Bidara Cina RW 03 | HIGH | 0.978 |
| 5 | Bidara Cina RW 11 | HIGH | 0.978 |

Talking points:

- **The formula.** `final_score = 0.6·H + 0.2·F + 0.2·T`. H is the class from the PPID 2025
  records, F the OpenStreetMap flood-prone share and T the share of low ground near the river.
  The weights come from AHP: direct records count three times each other signal.
- **Records dominate.** Every HIGH RW scores at least 0.6. An RW without records can reach at
  most 0.4, so it can never outrank a HIGH one.
- **No record is not safe.** 87 RW have no 2025 record. Click Bidara Cina RW 14 with
  **Identify Features**. It has no record but is fully inside tagged flood-prone areas and on
  low ground, so it scores 0.4 and ranks 19th. It is a candidate for a field check.
- **Four kelurahan have no records at all.** Kebon Manggis, Baru, Cijantung and Kalisari do
  not appear in the PPID 2025 recap. That is a gap in the source, not proof that they stayed
  dry.

## If something goes wrong

| Problem | Fix |
|---|---|
| Fewer than seven algorithms in the toolbox | The old plugin is still loaded. Uninstall it, close QGIS completely, reopen it and install the 1.2.0 ZIP |
| `... has no kelurahan folder with processed/inputs.gpkg` | **Corridor data folder** points at the wrong place. Pick `data\corridor` itself, not a kelurahan inside it |
| `<kelurahan> is missing ...` | That kelurahan is not prepared yet. Run steps 1 to 5 of [REPRODUCE_CORRIDOR](REPRODUCE_CORRIDOR.md) |
| No layer appears after a run | **Load layers on completion** was unticked, which QGIS remembers between runs. Drag `data\demo\corridor_map.gpkg` onto the map and add both its layers. They open styled |
| The batch loads 11 layers per kelurahan and no corridor map | The **Corridor map** column is empty, or QGIS runs the old plugin code. Open `corridor_pipeline.batch` again, which fills it, or reinstall the new ZIP and restart QGIS |
| No world map under the corridor | The laptop is offline, or the **Show the OpenStreetMap world map** column was unticked. Connect, then add it from **Browser → XYZ Tiles → OpenStreetMap** and drag it to the bottom of the Layers panel |
| The batch dialog has no **Corridor map** or **River line** column | QGIS is running the old plugin code. Uninstall KM Flood Priority, close QGIS completely, reopen it and install the new ZIP |
| `... holds a corridor map from another plugin version` | Delete `data\demo\corridor_map.gpkg`, or the file named in the message, and run the batch again |
| The batch file does not appear in the Open dialog | Check the folder `data\demo`, or switch the file type to **JSON files** |
| A batch row fails with a missing file | The batch was made on another laptop, or the data moved. Run `& $py scripts/make_demo_batch.py` again |
| `... has no rw_priority layer` | In the merge, a file that is not a pipeline result was selected, such as `corridor_priority.gpkg`. Select only the 10 kelurahan files |
| `ciliwung.gpkg` is missing | Run `& $py scripts/make_demo_batch.py` again. It writes the river from the newest `data\raw\osm\corridor_flood_*.json` |
| The river is under the RW | Drag **Kali Ciliwung** above `corridor_priority` in the Layers panel |
| The merge or the batch still shows the class style and no river | QGIS is running the old plugin code. Uninstall KM Flood Priority, close QGIS completely, reopen it and install the new ZIP. The merge log then says `Styled by final_score` |
| No Kali Ciliwung after a batch merge | The **River line** column was empty. Open `corridor_merge.batch`, which fills it |
| `RW ... appears in more than one input` | One kelurahan was selected twice, for example `part1_kampung_melayu.gpkg` and `kampung_melayu.gpkg` |
| The merged layer has no colours | Right-click the layer → **Properties** → **Symbology** → **Style** → **Load Style…** and pick `rw_priority.qml` (classes) or `corridor_priority.qml` (final_score) from the installed plugin's `styles` folder |
