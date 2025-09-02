import os
import sys
import asyncio
import aiohttp
import base64
from PIL import Image
from io import BytesIO
import urllib.parse
import glob

HELP_TEXT = """
Kontext Sample Image Generator
-----------------------------
Usage:
    python kontext_sample.py <input_image_path> [--count N]

Arguments:
    <input_image_path>   Path to the input image file (JPEG or PNG)
    --count N            (Optional) Number of images to generate (default: 1)

Environment:
    Set your API key in the environment variable BFL_API_KEY

Output:
    Images will be saved in the 'output' directory in this folder.

Example:
    python kontext_sample.py myphoto.jpg --count 3
"""

PROMPT = (
    "A waist-up portrait of a person in a studio setting with a bright, seamless light cyan background; "
    "the subject is centered in frame, facing forward. Retain the clothing, facial features, and hairstyle of the subject. "
    "illuminated only by bold magenta light from camera right and cool blue light from camera left, "
    "creating high contrast with soft falloff that wraps around the clothing and hair; "
    "shallow depth of field, smooth bokeh in the background; "
    "cinematic, editorial, vibrant, polished, moody, professional studio portrait"
    "Professional studio portrait with dramatic two-tone lighting and proper exposure."
)

# PROMPT = (
#     "A waist-up portrait in a studio setting with a dramatic two-tone lighting scheme. "
#     "The background is a bright seamless light blue background. "
#     "The subject is illuminated with bold magenta lighting from the right and cool blue lighting from the left, "
#     "creating a strong color contrast and a moody, stylized atmosphere. These are the only lights in the scene. "
#     "The lighting wraps around the subject with soft falloff, "
#     "emphasizing the contours of the clothing and hair. Retain the clothing, facial features, and hairstyle of the subject. "
#     "The composition is centered, with a shallow depth of field and smooth bokeh in the background. "
#     "The overall style is cinematic and editorial, with a polished, professional finish. "
#     "The lighting is bright and vibrant, creating a striking visual impact."
# )

def print_header():
    print("="*60)
    print("Kontext Sample Image Generator")
    print("="*60)

def encode_image(image_path):
    """Load and base64-encode the image file."""
    try:
        image = Image.open(image_path)
    except Exception as e:
        print(f"Error opening image: {e}")
        sys.exit(1)
    buffered = BytesIO()
    image.save(buffered, format="JPEG")
    return base64.b64encode(buffered.getvalue()).decode()

async def generate_and_poll(gen_idx, img_str, prompt, count, session, api_key, url, out_base):
    """Submit a generation request and poll for the result."""
    headers = {
        'accept': 'application/json',
        'x-key': api_key,
        'Content-Type': 'application/json',
    }
    payload = {
        'prompt': prompt,
        'input_image': img_str,
        # 'ratio': '3:2',
    }
    print(f"\n[Generation {gen_idx+1}] Submitting request...")
    async with session.post(url, headers=headers, json=payload) as resp:
        response = await resp.json()
    request_id = response.get("id")
    if not request_id:
        print(f"[Generation {gen_idx+1}] ERROR: No request ID returned. Skipping.")
        return

    print(f"[Generation {gen_idx+1}] Request ID: {request_id}")
    print(f"[Generation {gen_idx+1}] Polling for result...")

    poll_url = 'https://api.bfl.ai/v1/get_result'
    params = {'id': request_id}
    while True:
        await asyncio.sleep(1.5)
        async with session.get(poll_url, headers=headers, params=params) as poll_resp:
            result = await poll_resp.json()
        status = result.get("status")
        print(f"[Generation {gen_idx+1}] Status: {status}")
        if status == "Ready":
            result_url = result.get('result', {}).get('sample')
            if result_url:
                # Use provided out_base and always use .jpg extension
                output_dir = "output"
                os.makedirs(output_dir, exist_ok=True)
                base = out_base
                ext = ".jpg"
                if count > 1:
                    base = f"{base}_gen{gen_idx+1}"
                save_name = os.path.join(output_dir, f"{base}{ext}")
                i = 1
                while os.path.exists(save_name):
                    save_name = os.path.join(output_dir, f"{base}_{i}{ext}")
                    i += 1
                print(f"[Generation {gen_idx+1}] Downloading image to: {save_name}")
                async with session.get(result_url) as img_resp:
                    img_data = await img_resp.read()
                with open(save_name, "wb") as f:
                    f.write(img_data)
                print(f"[Generation {gen_idx+1}] Image saved successfully.")
            else:
                print(f"[Generation {gen_idx+1}] ERROR: No result URL found.")
            break
        elif status in ["Processing", "Queued", "Pending"]:
            continue
        else:
            print(f"[Generation {gen_idx+1}] ERROR: Unexpected status or error: {result}")
            break

async def process_image(image_path, count, session, api_key, url):
    # Use the original file's basename (without extension) for output
    out_base = os.path.splitext(os.path.basename(image_path))[0]
    img_str = encode_image(image_path)
    tasks = [
        generate_and_poll(i, img_str, PROMPT, count, session, api_key, url, out_base)
        for i in range(count)
    ]
    await asyncio.gather(*tasks)

async def main():
    print_header()
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(HELP_TEXT)
        sys.exit(0)

    input_image_path = None
    image_paths = []
    count = 1
    use_max = False

    # Parse sys.argv for input image, --count, --max
    args = sys.argv[1:]
    if args and not args[0].startswith("--"):
        input_image_path = args[0]
        args = args[1:]
    if "--count" in args:
        idx = args.index("--count")
        if idx + 1 < len(args):
            try:
                count = int(args[idx + 1])
            except ValueError:
                print("Invalid count value. Using 1.")
                count = 1
    if "--max" in args:
        use_max = True

    api_key = os.environ.get("BFL_API_KEY")
    if not api_key:
        print("ERROR: BFL_API_KEY environment variable not set.")
        print("Set your API key with: export BFL_API_KEY=your_key_here")
        sys.exit(1)

    endpoint_type = "max" if use_max else "pro"
    url = f'https://api.bfl.ai/v1/flux-kontext-{endpoint_type}'

    # If no input image path, process all images in ./input
    using_input_dir = False
    if not input_image_path:
        input_dir = "input"
        if not os.path.isdir(input_dir):
            print("No input image specified and './input' directory does not exist.")
            sys.exit(1)
        # Accept common image formats
        image_paths = sorted(
            glob.glob(os.path.join(input_dir, "*.jpg")) +
            glob.glob(os.path.join(input_dir, "*.jpeg")) +
            glob.glob(os.path.join(input_dir, "*.png")) +
            glob.glob(os.path.join(input_dir, "*.JPG")) +
            glob.glob(os.path.join(input_dir, "*.JPEG")) +
            glob.glob(os.path.join(input_dir, "*.PNG"))
        )
        if not image_paths:
            print("No images found in './input' directory.")
            sys.exit(1)
        print(f"Processing {len(image_paths)} images from './input' directory...")
        using_input_dir = True
    else:
        image_paths = [input_image_path]

    print(f"Number of generations per image: {count}")
    print(f"Endpoint: {url}")
    print(f"Prompt:\n{PROMPT}\n")

    async with aiohttp.ClientSession() as session:
        for img_path in image_paths:
            print(f"\n=== Processing: {img_path} ===")
            await process_image(img_path, count, session, api_key, url)
            # Move processed input file if using input directory
            if using_input_dir:
                processed_dir = "processed"
                os.makedirs(processed_dir, exist_ok=True)
                dest_path = os.path.join(processed_dir, os.path.basename(img_path))
                try:
                    os.rename(img_path, dest_path)
                    print(f"Moved processed input file to: {dest_path}")
                except Exception as e:
                    print(f"Could not move file {img_path} to {dest_path}: {e}")
    print("\nAll generations complete. Check the 'output' directory for results.")

if __name__ == "__main__":
    import aiohttp
    asyncio.run(main())