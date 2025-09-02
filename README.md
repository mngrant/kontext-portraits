# Kontext Image Generator

This repository provides a Python script to generate stylized portrait images using the BFL Kontext API. The script supports concurrent generation of multiple images, custom prompts, and robust polling for results.

## Features

- **Style Management:** Define and manage different "brand styles" in a `styles.json` file. Each style can have its own prompt, seed, aspect ratio, and other parameters.
- **Robust API Interaction:** The `kontext_api.py` module provides a centralized and robust way to interact with the BFL Kontext API.
- **Efficient Polling:** The polling mechanism now uses a timeout and exponential backoff to efficiently and politely check for results.
- **Improved Error Handling:** The scripts now have more specific error handling for different API responses and network issues.
- **Concurrent Generation:** Generate multiple images concurrently using `asyncio` and `aiohttp`.
- **Batch Processing:** Process all images in a specified input directory.
- **File Management:** Processed input images are moved to a `processed` directory to avoid reprocessing.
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
python kontext.py [input] [--style STYLE] [--prompt PROMPT] [--count COUNT] [--seed SEED] [--aspect_ratio ASPECT_RATIO] [--output_format OUTPUT_FORMAT]
```

-   `input`: Path to the input image file or directory. If omitted, it will process all images in the `input` directory.
-   `--style`: The style to use from `styles.json` (default: `default`).
-   `--prompt`: Override the prompt from the selected style.
-   `--count`: Number of images to generate per input (default: 1).
-   `--seed`: Seed for the generation. Overrides the seed from the style.
-   `--aspect_ratio`: Aspect ratio of the output image. Overrides the aspect ratio from the style.
-   `--output_format`: Output format of the image (jpeg or png). Overrides the output format from the style.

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
