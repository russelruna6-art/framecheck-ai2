# Framecheck V2

An experimental Streamlit video screening tool developed by Md Rasel Rana. It checks a limited sample of a video and reports tool names when the file contains them. It cannot certify authenticity, identify every editor or verify a caption. Keep personal, confidential and sensitive footage off this public demo.

Each video can be up to **200 MB** and **30 minutes** long. Both limits apply. The scan still samples up to 12 frames, so it may miss short edits in longer clips.

## Run

Use Python 3.12. On Streamlit Community Cloud use branch `main` and file `streamlit_app.py`. No API keys are required. For local use run the following from the repository root.

    python -m pip install -r requirements.txt
    python -m unittest discover -v
    python -m streamlit run streamlit_app.py

The browser uploads the video to the app host. A temporary directory contains the clip and samples during processing. Crops and results remain in the Streamlit session until cleared. The app does not post media to model providers. It downloads pinned model files from Hugging Face and verifies each SHA-256 digest. The first full run needs approximately 264 MB of downloads. The model cache is shared. One scan runs at a time per app process. If an optional model fails, the corresponding check can be unavailable. The quick scan requires just the 87 MB centre model.

## Interpreting a result

- Both modes check embedded Content Credentials locally using c2pa-python. Network retrieval of remote manifests and online certificate status are off. Trust depends on the local SDK configuration. The app only shows allow-listed software agents from supported actions on a valid or trusted active manifest. A valid signature does not prove what happened in a scene.
- Separate, unverified file tags may name an editing or export app and an AI generator. File names, titles, comments and arbitrary URLs do not count. An FFmpeg tag cannot identify the app. Tool names never change classifier scores.
- The quick scan uses [CommunityForensics ViT](https://huggingface.co/buildborderless/CommunityForensics-DeepfakeDet-ViT) on up to 12 centre crops at evenly spaced times. Each crop above 0.50 is flagged. The full scan also uses [AI vs Deepfake vs Real](https://huggingface.co/prithivMLmods/AI-vs-Deepfake-vs-Real-ONNX) on the same timestamps, resizing the full view to 224 square. An artificial or deepfake top class counts as a flag. A strict majority in both views produces a joint flag. A strict majority of unflagged frames in each gives no majority flag. Otherwise the comparison is inconclusive. Fewer than four samples, less than 75% coverage or a side under 224 pixels yields limited evidence. See the pilot below before using these checks.
- [YuNet](https://huggingface.co/opencv/face_detection_yunet) locates faces. The largest usable face per sample goes to the same three-class image model for an exploratory deepfake score. A score over 0.50 only warrants review. This is not a dedicated face-swap detector. No identity matching is performed.
- The first four seconds of audio are downmixed at 16 kHz. WebRTC voice activity and a signal-level check gate [AASIST](https://huggingface.co/SpeechAntiSpoofingBenchmarks/AASIST) for a speech spoof screen. The usable waveform is repeated to 64,600 samples as needed. Class 0 softmax above 0.50 triggers review. Spoofing can include synthesis or replay. Speech results have not been validated on social videos. Mouth movement and audio energy are compared in 80 ms steps over a short single-face sequence. This is a timing heuristic, not a speech-content or lip-sync forgery detector.
- [AI Source Detector](https://huggingface.co/onnx-community/ai-source-detector-ONNX) compares alternate sampled frames against a limited set of still-image styles. A named similarity requires a joint visual flag and at least three style samples with at least 75% of them exceeding 0.80 for the same named family. This experimental rule is uncalibrated and cannot identify which website generated a video. It is separate from tool tags and signed actions.
- **Explain this frame** checks all 16 ways of blurring four quadrants of the highest-scoring centre crop with an 18-pixel Gaussian blur. The SHAP view gives exact Shapley contributions for that specific masking game. LIME fits weighted ridge regression to the same masks using cosine distance, kernel width 0.25 and slope penalty 0.0001. The displayed error is weighted RMSE. These are sensitivity checks for one model. They cannot localise a forgery. The PDF includes the explanation after it is run.
- The short pre-recorded voice clips summarise the visual result only. Speech, metadata, timing, image style and face crops stay separate from the vote. No third-party speech service receives a clip or its results.

## Pilot evaluation

The [pilot summary](PILOT.md) gives counts and limitations. The [evaluation script](evaluate.py) uses the same comparison as the app. No uploaded media, reference clips or trained weights are stored in this repository.

## Plain-language results

When the quick scan finds no visual signs in the sampled regions, the result says “Your video looks real.” This describes the checked frames only. It does not verify the entire video. An all-positive quick scan says “Your video looks AI-generated.” Both headings describe visual estimates, with the scope of the checks explained below the heading. A mixed scan reports the count and time of the strongest signal. If a recognised generator tag conflicts with an otherwise clear scan, the summary reports an inconclusive result. File tags never modify the model scores. The optional comparison can also produce an inconclusive summary when a minority of its samples indicate possible AI generation, even when neither model reaches a majority. The pilot evaluates the underlying majority rule.
