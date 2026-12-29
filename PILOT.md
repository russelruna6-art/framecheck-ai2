# Visual comparison pilot

This small screening experiment is a warning against relying on the two-model vote. The combined rule was inconclusive on **43 of 48** videos. Only five decisions were returned (10.4% coverage). Treating a joint flag as a fake prediction and no majority flag as a real prediction, **two of those five matched the dataset labels**. There were two false alarms and one miss. These data do not establish the accuracy of the quick scan, speech, mouth timing, source attribution or explanation tools.

| Group | Dataset label | Joint flag | Neither majority | Inconclusive | Total |
|---|---|---:|---:|---:|---:|
| RealOrFake | Real | 2 | 1 | 9 | 12 |
| RealOrFake | Generated | 1 | 1 | 10 | 12 |
| Deepfake video | Real | 0 | 0 | 12 | 12 |
| Deepfake video | Fake | 0 | 0 | 12 | 12 |

All 48 produced 12 centre scores and 12 full-frame outputs each. At least one usable face was located in 13 of the 24 clips from the face dataset. The face-crop model does not vote in this comparison. This sample is small and may contain related scenes and repeated people. No overlap check against model pretraining data was possible. No thresholds were fitted to these results. The two image classifiers were not trained or calibrated together for video. This comparison is optional and should only be used to inspect disagreement.

## Reproduction

Run in Python 3.12 with the pinned app dependencies. The models use CPU inference. The [per-clip results](pilot.jsonl) contain no video, personal file paths or filenames. The primary field is the mean centre score for descriptive use only. Decisions use strict within-view majorities, as defined in review.py. The original run used three partitions by index modulo three. Each sees the same inputs and runs the same comparison. Speech processing is independent and excluded from the vote.

1. Obtain the original videos.zip from [RealOrFake](https://huggingface.co/datasets/hafsasalman02/RealOrFake/tree/34dcb014374c0b962d2ed7d709ea244e0b010c92) subject to the dataset terms. Keep the archive intact. The script selects 12 filenames per class with a fresh Python random.Random(42) per sorted class list. Labels come from the real_256 and fake_256 directories.
2. Use [angads24/deepfake-video](https://huggingface.co/datasets/angads24/deepfake-video/tree/3470af66b50e6d715f108bdfa67342907137e1f4) subject to its terms. For each label real and fake, use the same selection rule on the sorted repository paths containing /real/ or /fake/ and ending in .mp4. In sample order, place the 12 selected videos for each label beside the zip as real0.mp4 through real11.mp4 and fake0.mp4 through fake11.mp4. Labels are the dataset annotations and were not independently authenticated.
3. Run `python evaluate.py /path/to/inputs > results.jsonl`. The evaluator passes only file bytes and the mp4 format to the app. Keep failures and abstentions in the denominator. No training takes place.

The media itself is excluded. Consult the dataset maintainers for reuse terms.
