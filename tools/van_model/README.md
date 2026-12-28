# Van model

A simplified 3D model of the reference van (VW California T7 with awning, pop-up roof and two solar
modules). It renders the image on the docs page "Tested hardware" that shows where the outside
thermometer sits. The scripts are the model's source; `out/` is generated and not committed.

Render it again after a change (Blender 5.3, Pillow 10.1 or later; about 20 seconds with
an NVIDIA GPU, longer on the CPU):

```sh
python3 tools/van_model/textures.py                                    # body paint
blender -b --factory-startup -P tools/van_model/build.py               # out/van.blend and the renders
python3 tools/van_model/compose.py                                     # docs/assets/outside-thermometer-position.jpg
```

- **From data sheets:** length, width, height and wheelbase of the van; size of the solar modules
  (925 × 780 × 4 mm each) and of the thermometer.
- **Estimated from photos:** everything else, including the awning and the position of the modules.
- The thermometer is orange only to make it visible. The model has no logos and no number plate.
