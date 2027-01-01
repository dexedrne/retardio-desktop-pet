Each little-endian rig contains the textured mesh and animation transforms for one Retardio. The first field on each line of [characters.txt](../characters.txt) is the model filename without the extension. The rest is the menu label. See the [asset license](../sprites/LICENSE).

The first eleven unsigned 32-bit words give the vertex count, index count and nine clip lengths at 24 samples per second. Clip order matches the enum in `model.c`. Each vertex contains nine floats (XYZ, UV, four weights) and four byte-sized joint indices. Unsigned 32-bit triangle indices follow. Every frame stores 24 row-major 3×4 skinning matrices with horizontal root motion removed. The last 4 MiB hold the 1024×1024 BGRA texture, bottom row first.

The ten extra routines are computed by [dances.h](../dances.h) at render time. Their IDs start at 9. The renderer maps the two joint orders into one skeleton at load time, so adding dances does not change the rig file format.
