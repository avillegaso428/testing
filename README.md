# AVR Step Assessment (Python)

This script loads a MATLAB `.mat` step response and computes:

1. `% Overshoot`
2. `t10`, `t90`, and rise-time `Tr = t90 - t10`
3. Settling time `Ts` (first entry to ±band that remains inside forever)
4. Damping ratio `ξ` from overshoot ratio `sp` in 0..1:

\[
\xi = \frac{-\ln(sp)}{\sqrt{\pi^2 + (\ln(sp))^2}}
\]

## Script

`avr_assessment_graph.py`

## Usage

### Generic vectors MAT

```bash
python3 avr_assessment_graph.py --mat-file your_data.mat --time-key t --signal-key y --signal-label ETRM --title "ETRM step" --output avr_assessment.svg --excel-output avr_data.xlsx
```

### X/Y/Ylabels MAT format (common recorder export)

```bash
python3 avr_assessment_graph.py --mat-file your_data.mat --channel-name ETRM --time-col 0 --title "ETRM step" --output avr_assessment.svg --excel-output avr_data.xlsx
```

## Outputs

- If `--output` is omitted, a unique SVG name is generated with timestamp and channel label.
- If `--excel-output` is omitted, a unique XLSX name is generated with timestamp and channel label.
- Excel export includes exactly two columns: time and selected channel, with headers.

## File selection

If `--mat-file` is omitted, the script first opens a Tkinter GUI file chooser
(starting at the script folder). If GUI is unavailable or cancelled, it falls back to
terminal input.

## Notes

- The loader first tries `X`, `Y`, `Ylabels` format (including nested structs/cells, case-insensitive keys), then falls back to generic numeric vectors.
- Intended step is rounded to the nearest multiple of `--intended-step-multiple-pct` (default `5%`).
- Settling band defaults to `±2%` of intended step size (configurable with `--settle-band-pct`).

- The script also exposes `load_one_channel(...)` with behavior aligned to your existing working loader.

- Plot style uses serif fonts, minor/major grids, and bottom-outside legend to match your report template.


### Plot sizing and legend spacing

You can tweak the aspect ratio and bottom legend spacing from CLI:

```bash
python3 avr_assessment_graph.py \
  --mat-file your_data.mat \
  --fig-width 8.5 --fig-height 6.5 \
  --legend-y -0.24 --bottom-margin 0.38
```

- Smaller `--fig-width` (or larger `--fig-height`) makes the figure less wide.
- More negative `--legend-y` moves legend farther down.
- Larger `--bottom-margin` creates more space between x-axis title and legend.
