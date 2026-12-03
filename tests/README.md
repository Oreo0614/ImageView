# Test media

The repository does not ship third-party RAW/JPEG sample photos. To run the
GUI tests locally, create these folders and put your own test images there:

```
tests/demo/
  DSC_2041.JPG ... DSC_2048.WEBP, P1000123.RW2, BURST_0001.JPG ...
tests/fixtures/
  IMG_1001.JPG ... IMG_1008.HEIC, DSC_0001.ARW
tests/landscapes/
  source JPEGs used to generate the demo folder
```

`test_ui.py` expects `tests/fixtures`; `test_features.py` expects both
`tests/demo` and `tests/fixtures`. The images are intentionally ignored by
`.gitignore` because they come from third-party camera/photo samples.

The application itself does not need these folders; they are only test input.
