# Kontext Image Generator

This repository provides a Python script to generate stylized portrait images using the BFL Kontext API. The script supports concurrent generation of multiple images, custom prompts, job persistence, and robust polling for results.

## Features

- **Style Management:** Define and manage different "brand styles" in a `styles.json` file. Each style can have its own prompt, seed, aspect ratio, and other parameters.
- **Robust API Interaction:** The `kontext_api.py` module follows Black Forest Labs API guidance, including polite retry handling and a descriptive user-agent.
- **Persistent Job Tracking:** Every request is recorded in `job_tracker.json`, making it easy to resume unfinished generations after an interruption.
- **Efficient Polling:** The polling mechanism uses configurable timeouts and exponential backoff to efficiently and politely check for results.
- **Improved Error Handling:** The scripts now have more specific error handling for different API responses and network issues.
- **Concurrent Generation:** Generate multiple images concurrently using `asyncio` and `aiohttp`.
- **Batch Processing:** Process all images in a specified input directory.
- **File Management:** Input images stay in place until all related jobs finish, then they are safely moved to the `processed` directory to avoid reprocessing.
- **Flexible Output:** Output images are saved with unique filenames to avoid overwriting.
- **User-Friendly CLI:** A user-friendly command-line interface with clear help messages.

## Requirements

- Python 3.7+
- aiohttp
- Pillow
- requests

Install dependencies with:

```bash
pip install -r requirements.txt
```

## Setup

1.  **Set your API key** as an environment variable:

    ```bash
    export BFL_API_KEY=your_api_key_here
    ```

2.  **Prepare your input image(s):**
    - For single image mode, provide a JPEG or PNG file path as an argument.
    - For batch mode, place images in the `input` directory (create it if it doesn't exist).

3.  **Configure your styles:**
    - Edit the `styles.json` file to define your brand styles. You can add as many styles as you want. Each style should have a unique name and can include a `prompt`, `seed`, `aspect_ratio`, and `output_format`.

## Usage

```bash
python kontext.py [input] [options]
```

- `input` – Optional path to a source image or directory. If omitted, the script processes everything in `./input`.
- `--style / -st` – Style key from `styles.json` (default: `default`).
- `--prompt / -p` – Replace the style prompt entirely.
- `--append_prompt / -ap` – Append extra text to the resolved prompt.
- `--count / -c` – Number of generations per source image (default: 1).
- `--seed / -s` – Base seed to use (increments per generation when `--count` > 1).
- `--random_seed / -rs` – Force a fresh random seed for every generation.
- `--aspect_ratio / -ar` – Override the style aspect ratio (e.g. `16:9`).
- `--output_format / -of` – Override the style output format (`jpeg` or `png`).
- `--max` – Target the `flux-kontext-max` endpoint instead of `flux-kontext-pro`.
- `--timeout / -t` – Per-job polling timeout in seconds (default: 300).

**Examples:**

Generate an image using the default style:
```bash
python kontext.py myphoto.jpg
```

Generate 3 images using the "dramatic" style:
```bash
python kontext.py myphoto.jpg --style dramatic --count 3
```

Batch process all images in the `input` directory with a custom prompt:
```bash
python kontext.py --prompt "A photo of a person in a futuristic city"
```

Resume pending work after an interruption (no need to specify inputs again):
```bash
python kontext.py
```

## Resuming interrupted jobs

- Every generation request is persisted to `job_tracker.json`.
- If the process stops early (network issue, manual interrupt, etc.), re-run `python kontext.py` with the same parameters (or just `python kontext.py` to pick up tracked work) and the tracker will resume polling and downloads.
- Jobs that completed successfully are marked as `completed`; pending jobs continue polling without re-submitting the request.
- Input files are only moved to `./processed` once all tracked jobs for that image are finished, so you can safely restart runs.

## Troubleshooting

-   **`BFL_API_KEY not set`:** Make sure you have set the `BFL_API_KEY` environment variable correctly.
-   **`styles.json not found`:** Make sure you have a `styles.json` file in the same directory as the script.
-   **`Style not found`:** Make sure the style you are trying to use is defined in `styles.json`.
-   **`No input image specified`:** Make sure you provide an input image or that the `input` directory exists and contains images.
-   **`Request timed out`:** Your network connection might be slow or the API might be under heavy load. Try again later.

## Contributing

Contributions are welcome! Please feel free to submit a pull request or open an issue.

## License

This project is for demonstration and testing purposes.
