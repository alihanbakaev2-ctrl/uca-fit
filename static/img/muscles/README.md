# Muscle-group emblems

Drop one transparent PNG per library tile into this folder. Landing tiles and
group headers read these files through Django static.

## Filenames

- `chest.png`
- `back.png`
- `shoulders.png`
- `biceps.png`
- `triceps.png`
- `forearms.png`
- `quadriceps.png`
- `hamstrings.png`
- `glutes.png`
- `calves.png`
- `core.png`
- `full_body.png`
- `cardio.png`

## Target size

- Dimensions: **256 × 256**
- Format: transparent PNG
- File size: **under 40 KB** each

If a file is missing, the UI falls back to the SVG icon from
`templates/components/icon.html` so the app never shows a broken image.
