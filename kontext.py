import os
import sys
import asyncio
import aiohttp
import glob
import json
import argparse
import random
from kontext_api import encode_image, generate_and_poll

def print_header():
    print("="*60)
    print("Kontext Image Generator")
    print("="*60)

async def process_image(session, semaphore, api_key, endpoint_type, prompt, seed, aspect_ratio, output_format, random_seed, image_path, count, using_input_dir):
    out_base = os.path.splitext(os.path.basename(image_path))[0]
    img_str = encode_image(image_path)
    if not img_str:
        return

    if using_input_dir:
        processed_dir = "processed"
        os.makedirs(processed_dir, exist_ok=True)
        dest_path = os.path.join(processed_dir, os.path.basename(image_path))
        try:
            os.rename(image_path, dest_path)
            print(f"Moved processed input file to: {dest_path}")
        except Exception as e:
            print(f"Could not move file {image_path} to {dest_path}: {e}")

    tasks = []
    for i in range(count):
        if random_seed:
            current_seed = random.randint(0, 2**32 - 1)
        else:
            current_seed = seed + i if seed is not None else None
        tasks.append(
            generate_and_poll(session, semaphore, api_key, endpoint_type, img_str, prompt, out_base, i, count, current_seed, aspect_ratio, output_format)
        )
    await asyncio.gather(*tasks)

async def main():
    parser = argparse.ArgumentParser(description="Kontext Image Generator")
    parser.add_argument("input", nargs='?', default=None, help="Path to the input image file or directory.")
    parser.add_argument("-st", "--style", default="default", help="The style to use from styles.json.")
    parser.add_argument("-p", "--prompt", default=None, help="Override the prompt from the selected style.")
    parser.add_argument("-ap", "--append_prompt", default=None, help="A string to append to the end of the prompt.")
    parser.add_argument("-c", "--count", type=int, default=1, help="Number of images to generate per input.")
    parser.add_argument("-s", "--seed", type=int, default=None, help="Seed for the generation.")
    parser.add_argument("-rs", "--random_seed", action="store_true", help="Use a random seed for each generation if count > 1.")
    parser.add_argument("-ar", "--aspect_ratio", default=None, help="Aspect ratio of the output image.")
    parser.add_argument("-of", "--output_format", default=None, help="Output format of the image (jpeg or png).")
    parser.add_argument("--max", action="store_true", help="Use the max endpoint.")
    parser.add_argument("-t", "--timeout", type=int, default=300, help="Polling timeout in seconds.")


    args = parser.parse_args()

    print_header()

    # Load styles
    try:
        with open("styles.json", "r") as f:
            styles = json.load(f)
    except FileNotFoundError:
        print("styles.json not found. Please create it.")
        sys.exit(1)

    # Get style
    style = styles.get(args.style)
    if not style:
        print(f"Style '{args.style}' not found in styles.json.")
        sys.exit(1)

    # Override style with args
    prompt = args.prompt or style.get("prompt")
    if args.append_prompt:
        prompt = f"{prompt} {args.append_prompt}"
    seed = args.seed or style.get("seed")
    aspect_ratio = args.aspect_ratio or style.get("aspect_ratio")
    output_format = args.output_format or style.get("output_format")

    if not prompt:
        print("No prompt provided. Please provide a prompt in the style or as an argument.")
        sys.exit(1)

    api_key = os.environ.get("BFL_API_KEY")
    if not api_key:
        print("ERROR: BFL_API_KEY environment variable not set.")
        print("Set your API key with: export BFL_API_KEY=your_key_here")
        sys.exit(1)

    # Get image paths
    image_paths = []
    using_input_dir = False
    if not args.input or os.path.isdir(args.input):
        input_dir = args.input or "input"
        if not os.path.isdir(input_dir):
            print(f"Input directory '{input_dir}' not found.")
            sys.exit(1)
        
        image_patterns = ["*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG"]
        for pattern in image_patterns:
            image_paths.extend(glob.glob(os.path.join(input_dir, pattern)))
        
        if not image_paths:
            print(f"No images found in '{input_dir}'.")
            sys.exit(1)
        
        image_paths = sorted(image_paths)
        print(f"Processing {len(image_paths)} images from '{input_dir}'...")
        using_input_dir = True
    else:
        if not os.path.exists(args.input):
            print(f"Error: Input image not found at {args.input}")
            sys.exit(1)
        image_paths = [args.input]

    random_seed_enabled = args.random_seed or (args.count > 1 and args.seed is None)

    # Set semaphore limit
    semaphore = asyncio.Semaphore(6)
    endpoint_type = "max" if args.max else "pro"

    print(f"Using style: {args.style}")
    print(f"Number of generations per image: {args.count}")
    print(f"Endpoint: flux-kontext-{endpoint_type}")
    print(f"Prompt:\n{prompt}\n")

    async with aiohttp.ClientSession() as session:
        tasks = []
        for img_path in image_paths:
            print(f"\n=== Processing: {img_path} ===")
            tasks.append(
                process_image(session, semaphore, api_key, endpoint_type, prompt, seed, aspect_ratio, output_format, random_seed_enabled, img_path, args.count, using_input_dir)
            )
        await asyncio.gather(*tasks)


    print("\nAll generations complete. Check the 'output' directory for results.")

if __name__ == "__main__":
    asyncio.run(main())
