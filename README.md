# Kontext Sample Image Generator

This repository provides a Python script to generate stylized portrait images using the BFL Kontext API. The script supports concurrent generation of multiple images and saves results to an output directory.

## Features

- **Easy-to-edit prompt** for creative control.
- **Concurrent generation** of multiple images using `asyncio` and `aiohttp`.
- **Automatic polling** for results and image download.
- **Batch mode:** If no input image is specified, all images in the `input` directory are processed.
- **Processed management:** After processing, input images are moved to the `processed` directory.
- **Output management:** Images are saved in an `output` subdirectory with unique filenames and `.jpg` extension.
- **Helper text and usage instructions** for ease of use.

## Requirements

- Python 3.7+
- [aiohttp](https://pypi.org/project/aiohttp/)
- [Pillow](https://pypi.org/project/Pillow/)

Install dependencies with:

```bash
pip install aiohttp Pillow
```

## Setup

1. **Set your API key** as an environment variable:

    ```bash
    export BFL_API_KEY=your_api_key_here
    ```

2. **Prepare your input image(s):**
    - For single image mode, provide a JPEG or PNG file path as an argument.
    - For batch mode, place images in the `input` directory (create it if it doesn't exist).

## Usage

```bash
python kontext_sample.py <input_image_path> [--count N] [--max]
```

- `<input_image_path>`: Path to your input image file. If omitted, all images in the `input` directory will be processed.
- `--count N`: (Optional) Number of images to generate per input (default: 1).
- `--max`: (Optional) Use the "max" endpoint instead of the default "pro".

**Examples:**

Generate 3 images from a single file:
```bash
python kontext_sample.py myphoto.jpg --count 3
```

Batch process all images in the `input` directory:
```bash
python kontext_sample.py --count 2
```

Use the "max" endpoint:
```bash
python kontext_sample.py myphoto.jpg --max
```

## Output

- Generated images are saved in the `output` directory with the original basename and `.jpg` extension.
- If a file with the same name exists, a number is appended to avoid overwriting.
- When using the `input` directory, processed images are moved to the `processed` directory.

## Customization

- Edit the `PROMPT` variable in `kontext_sample.py` to change the creative prompt sent to the API.

## License

This project is for demonstration and testing purposes.
