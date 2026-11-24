# ISO Insert Calculator

A Streamlit app that decodes turning insert part numbers and estimates volume and weight per insert.

## Input and results

Upload a UTF-8 CSV or the first worksheet of an XLSX file with a `part_number` or `Name` column. Enter `hole_diameter_mm` for a known cylindrical bore. For a countersink, add the diameter and depth in `top_countersink_diameter_mm` and `top_countersink_depth_mm`. For a two-sided countersink, also enter the matching `bottom_countersink_diameter_mm` and `bottom_countersink_depth_mm` fields. The sample hole measurements are illustrative. Use the drawing values for your parts. Select **Auto**, **ISO metric**, or **ANSI inch**, and optionally supply a batch density in g/cm³. Separate the three ANSI dimension tokens with spaces if the compact designation is ambiguous.

The decoder accepts compact or spaced designations and retains trailing labels such as `Z1`, `W`, and `R-Wiper` separately from the normalized designation. It recognizes the round insert `M0` marker whether attached, spaced, or hyphenated. Geometry stays blank when a size or thickness code is absent from the rule tables.

Download the Excel template from the sidebar and paste designations into the first worksheet. The app preserves input order, flags individual rows that need review, and exports detailed fields and assumptions as an Excel workbook. Weight is reported in grams using estimated volume in mm³ multiplied by density in g/cm³ and divided by 1,000.

Select **Manual entry** to type one part number per line or paste tab-separated rows from the Excel template without headers. Select **Demo grade** to try an illustrative batch density of 15.0 g/cm³. Use **Custom density** to enter the actual material density, or leave it blank to omit weight. The results workbook records the grade and density used.

Open **Tolerance reference** for limits by class, including the shape and size lookup for class M. Use **Show per-insert tolerances** to compare the resolved limits in the results table. **Exceptions** lists rows with incomplete geometry or input errors.

## Geometry assumptions

The calculator applies the catalog dimensions in `rules/catalog_dimension_overrides.json` to matching normalized ISO base designations. The results workbook identifies the dimension basis and catalog URL. Suffix variants use these base dimensions for estimates. Catalog values for another manufacturer's part do not establish the dimensions of a particular suffix variant.

Gross volume uses an ideal circular or polygonal body, including a six-sided tangential outline with alternating 80° and 160° corners for trigons. It uses the nominal inscribed circle at the cutting face and tapers the profile by the coded clearance angle over the nominal thickness. Mounting-hole thumbnails pair the insert outline viewed from above with a cross-section of its coded mounting style. Both views are schematic.

Net volume subtracts a centered cylindrical bore and the additional material removed by the coded countersinks. A configuration without a fixing hole uses the gross estimate as its modeled net. Net stays blank for special configurations or an incomplete set of mounting dimensions. When only the bore is known for a countersunk hole, the workbook reports a bore-only volume separately. Both gross and net estimates exclude corner rounding, chipbreakers, coatings, and other manufacturer-specific detail. Keep the JSON tables synchronized with the Markdown when revising the rules.

## Run locally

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
