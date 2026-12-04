# PlotTrace — NE111 Plot Digitizer

## Deploy (required for submission)
1. Create a new public GitHub repository at https://github.com/new (for example `ne111-plot-digitizer`).
2. Upload `app.py` and `requirements.txt` to the repository root. Commit changes. The README and test file are optional.
3. Visit https://share.streamlit.io/ and sign in with GitHub. Choose Create app, then deploy an app from GitHub.
4. Select your repository and branch (`main` in most cases), enter `app.py` as the main file path, and deploy. Use Python 3.11 or 3.12 if offered.
5. Open the resulting URL in a private/incognito window to verify the TA can access it without signing in. Try the built-in example and download a CSV.
6. Submit `app.py` to LEARN and paste the actual public Streamlit URL into the submission comment.

## Local run
```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## How to use
- Upload PNG/JPEG/GIF/TIFF (first frame of multi-frame files), or try the built-in example.
- Click the intersection of the two reference axes (O), then a known X-axis tick (X), then a known Y-axis tick (Y). Enter the true coordinates for these reference points in the sidebar. On logarithmic axes, the reference values must be positive. Apply calibration.
- For the built-in example, click (0,0), (10,0), and (0,50); defaults match these values. The affine calculation handles rotated and skewed axes.
- Name each dataset, click data points, add datasets, undo points, or delete datasets. Edit the live table to move markers. Zoom and pan using the sliders.
- Set axis labels, then download the CSV. Each dataset occupies two adjacent columns. The first row contains names, the second row contains axis labels; unequal-length datasets are padded with blank cells.
- To recalibrate, repick axes or change reference values and apply again. Existing points are converted from their former image positions.

## Verification
`python test_core.py` tests calibration, reverse mapping, rotation, linear/log axes, image formats and CSV output. Browser interaction and cloud deployment still need a smoke test on the deployed application. The test file is optional for deployment.

## Calibration model
The reference pixels form a 2D basis. Solve the linear system to obtain fractional coordinates along the reference axes. Interpolate in raw axis units for linear axes, or in log10 units before exponentiating for logarithmic axes. The inverse transform maps edited numerical values back to pixel positions.

## Limitations
Manual point selection; first frame/page for animated GIF or multipage TIFF; no perspective or curved-page correction. Zoom does not create new image detail. Data is stored only in the active browser session; download before closing or refreshing. Public hosting is not included in the package and must be completed in the student's account.
