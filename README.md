# ISO Insert Calculator

A Streamlit app that decodes turning insert part numbers and estimates volume and weight per insert.

## Input and results

Upload a UTF-8 CSV or the first worksheet of an XLSX file with a `part_number` or `Name` column. Enter `hole_diameter_mm` for a known cylindrical bore. For a countersink, add the diameter and depth in `top_countersink_diameter_mm` and `top_countersink_depth_mm`. For a two-sided countersink, also enter the matching `bottom_countersink_diameter_mm` and `bottom_countersink_depth_mm` fields. The sample hole measurements are illustrative. Use the drawing values for your parts. Select **Auto**, **ISO metric**, or **ANSI inch**, and optionally supply a batch density in g/cm³. Separate the three ANSI dimension tokens with spaces if the compact designation is ambiguous.

The decoder accepts compact or spaced designations and retains trailing labels such as `Z1`, `W`, and `R-Wiper` separately from the normalized designation. It recognizes the round insert `M0` marker whether attached, spaced, or hyphenated. Geometry stays blank when a size or thickness code is absent from the rule tables.

Download the Excel template from the sidebar and paste designations into the first worksheet. The app preserves input order, flags individual rows that need review, and exports detailed fields and assumptions as an Excel workbook. Weight is reported in grams using estimated volume in mm³ multiplied by density in g/cm³ and divided by 1,000.

Select **Manual entry** to type one part number per line or paste tab-separated rows from the Excel template without headers. Turn on **Enter hole dimensions directly** to enter part numbers, bore diameters, and countersink measurements into an editable table. Select **Demo grade** to try an illustrative batch density of 15.0 g/cm³. Use **Custom density** to enter the actual material density, or leave it blank to omit weight. The results workbook records the grade and density used.

Open **Tolerance reference** for limits by class, including the shape and size lookup for class M. Use **Show per-insert tolerances** to compare the resolved limits in the results table. **Exceptions** lists rows with incomplete geometry or input errors.

## Geometry assumptions

The results and Excel report show the **Bore basis** beside net weight. **Verified ISO 6987 match** indicates a documented designation lookup. **Table size estimate** uses the nominal bore for a matching size without verifying that the part conforms. **Interpolated estimate** uses adjacent table entries. **44% fallback estimate** uses the size ratio outside the table. User-entered bores and inserts without a fixing hole are identified separately.

When there is no measured or verified bore, a matching ISO 6987 Table 1 size supplies the nominal bore for rough weight. If an unlisted size sits between two table entries and no opted-in catalog value is available, the app linearly interpolates between their bore diameters. Sizes outside the table retain the **44%-of-size** fallback. Round inserts use the separate round diameter groups. For **X**, the calculator assumes a cylindrical hole for rough weight and labels the estimate explicitly. The app leaves the estimate blank if the required geometry is unavailable or the bore would not fit the modeled blank. A size-based estimate does not establish ISO compliance or change the displayed tolerances or gross geometry.

Select **Palbit** when the batch is confirmed to use the cataloged Palbit parts. The lookup includes verified bores for selected exact Z1 designations. For an unlisted Table 1 size, **Allow catalog estimates** can use catalog matches as references. **Bore deductions** counts only rows where a bore was actually subtracted.

The expanded ISO 6987 lookup uses the Table 1 cylindrical diameter `d1` for verified metric TC, TP, SC, SP, and CP size entries (Tables 3–6 and 8), where the decoded inscribed circle agrees with the documented size. Existing CC and ISO 3364 lookups still apply. The expanded lookup requires tolerance class M, mounting code T or W, and no unverified suffix. It does not extrapolate to nearby sizes, round inserts, or other families.

With only a bore diameter, net volume deducts a full-thickness cylinder. This is a bore-only weight estimate. The app can still deduct countersinks when the user supplies all applicable measurements.

The app uses a measured bore first. For supported metric designations, it can also use an exact entry from ISO 6987 or ISO 3364 or a matching catalog entry for the selected manufacturer. A conflicting exact manufacturer entry takes precedence over the ISO value and is flagged in the workbook. An undocumented suffix blocks automatic use of a base designation. Enable **Allow catalog estimates** to use a listed base-designation reference for rough estimates. The lookup currently covers a limited set of entries in `rules/bore_diameters.json`. The results show the diameter and source, and Excel also records the source URL.

The calculator applies the catalog dimensions in `rules/catalog_dimension_overrides.json` to matching normalized ISO base designations. The results workbook identifies the dimension basis and catalog URL. Suffix variants use these base dimensions for estimates. Catalog values for another manufacturer's part do not establish the dimensions of a particular suffix variant.

Gross volume uses an ideal circular or polygonal body, including a six-sided tangential outline with alternating 80° and 160° corners for trigons. It uses the nominal inscribed circle at the cutting face and tapers the profile by the coded clearance angle over the nominal thickness. Mounting-hole thumbnails pair the insert outline viewed from above with a cross-section of its coded mounting style. Both views are schematic.

Net volume subtracts a centered cylindrical bore when its diameter is known or estimated. If all coded countersink dimensions are supplied, it also deducts the countersinks. For configuration X, the calculation deducts only the cylindrical bore. A configuration without a fixing hole uses the gross estimate as its modeled net. Both gross and net estimates exclude corner rounding, chipbreakers, coatings, and other manufacturer-specific detail. Keep the JSON tables synchronized with the Markdown when revising the rules.

## Run locally

On Windows, double-click **Launch Calculator.cmd**. The first run creates a Python environment under your local application data folder and downloads the dependencies. Keep the command window open while using the calculator. The browser opens the local app, and closing the command window stops it.

Use Python 3.12.

```shell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Push the contents of this folder to the root of a GitHub repository.
2. Create a Streamlit Community Cloud app using that repository and select `app.py` as the entry point.
3. In **Advanced settings → Secrets**, add the API key and, optionally, the model override.

```toml
OPENAI_API_KEY = "your-key-here"
# OPENAI_MODEL = "gpt-6-luna"
```

Use the same values in a local `.streamlit/secrets.toml` file for local AI assistance. The local secrets file is ignored by Git. The deployed app reads the key in the background, and users never enter a key.

AI guidance runs only when requested. It can suggest an indicative material density range or explain a selected result. It sends the material text and selected calculation fields to OpenAI and leaves calculation inputs untouched. Uploaded files are processed by the app, and the calculator works without AI configuration.
