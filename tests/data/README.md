# Test data

Conversion tests need a small Aperio `.svs` file. It is not committed here.

Download the public OpenSlide test slide (1.9 MB):

```bash
curl -L -o tests/data/CMU-1-Small-Region.svs \
  https://openslide.cs.cmu.edu/download/openslide-testdata/Aperio/CMU-1-Small-Region.svs
```

Then run:

```bash
SVS2DICOM_TEST_SLIDE=tests/data/CMU-1-Small-Region.svs pytest
```
