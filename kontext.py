import os
import sys
import asyncio
import aiohttp
import glob
import json
import argparse
import random
from kontext_api import encode_image, generate_and_poll
from job_tracker import JobTracker

def print_header():
    print("=" * 60)
    print("Kontext Image Generator")
    print("=" * 60)


async def process_image(
    session,
    semaphore,
    api_key,
    endpoint_type,
    prompt,
    seed,
    aspect_ratio,
    output_format,
    random_seed_enabled,
    image_path,
    count,
    using_input_dir,
    job_tracker: JobTracker,
    total_timeout: int,
    allow_new_jobs: bool = True,
) -> bool:
    abs_image_path = os.path.abspath(image_path)
    out_base = os.path.splitext(os.path.basename(abs_image_path))[0]

    pending_jobs = job_tracker.get_jobs_for_image(abs_image_path, statuses=("pending",))
    pending_by_index = {job.get("generation_index", 0): job for job in pending_jobs}

    tasks = []

    # Resume any pending jobs tracked for this image.
    for job in pending_jobs:
        gen_idx = job.get("generation_index", 0)
        job_seed = job.get("seed")
        job_count = job.get("count", count)
        job_aspect_ratio = job.get("aspect_ratio", aspect_ratio)
        job_output_format = job.get("output_format", output_format)
        tasks.append(
            generate_and_poll(
                session,
                semaphore,
                api_key,
                endpoint_type,
                prompt,
                out_base,
                gen_idx,
                job_count or count,
                job_seed,
                job_aspect_ratio,
                job_output_format,
                total_timeout,
                job_tracker,
                abs_image_path,
                img_str=None,
                job_entry=job,
            )
        )

    new_indices = [idx for idx in range(count) if allow_new_jobs and idx not in pending_by_index]
    img_str = None
    if new_indices:
        if not os.path.exists(image_path):
            print(f"WARNING: Cannot submit new jobs for {image_path}; source image not found.")
            new_indices = []
        else:
            img_str = encode_image(image_path)
            if not img_str:
                print(f"ERROR: Skipping {image_path}; encoding failed.")
                return False

    for idx in new_indices:
        if random_seed_enabled:
            current_seed = random.randint(0, 2**32 - 1)
        else:
            current_seed = seed + idx if seed is not None else None
        tasks.append(
            generate_and_poll(
                session,
                semaphore,
                api_key,
                endpoint_type,
                prompt,
                out_base,
                idx,
                count,
                current_seed,
                aspect_ratio,
                output_format,
                total_timeout,
                job_tracker,
                abs_image_path,
                img_str=img_str,
                job_entry=None,
            )
        )

    if not tasks:
        print(f"No pending or new jobs for {image_path}.")
        return True

    results = await asyncio.gather(*tasks, return_exceptions=True)
    success = True
    for result in results:
        if isinstance(result, Exception):
            print(f"ERROR: Generation task raised an exception: {result}")
            success = False
        elif result is False:
            success = False

    if success and using_input_dir and os.path.exists(image_path):
        if not job_tracker.has_pending_jobs(abs_image_path):
            processed_dir = "processed"
            os.makedirs(processed_dir, exist_ok=True)
            dest_path = os.path.join(processed_dir, os.path.basename(image_path))
            try:
                os.replace(image_path, dest_path)
                print(f"Moved processed input file to: {dest_path}")
            except OSError as exc:
                print(f"WARNING: Could not move file {image_path} to {dest_path}: {exc}")

    return success

async def main():
    parser = argparse.ArgumentParser(description="Kontext Image Generator")
    parser.add_argument("input", nargs="?", default=None, help="Optional path to a source image or directory. Defaults to the ./input folder.")
    parser.add_argument("-st", "--style", default="default", help="Style key from styles.json (default: default).")
    parser.add_argument("-p", "--prompt", default=None, help="Override the style prompt entirely.")
    parser.add_argument("-ap", "--append_prompt", default=None, help="Append extra text to the resolved prompt.")
    parser.add_argument("-c", "--count", type=int, default=1, help="Number of generations per source image (each tracked separately).")
    parser.add_argument("-s", "--seed", type=int, default=None, help="Base seed to use; increments per generation when count > 1.")
    parser.add_argument("-rs", "--random_seed", action="store_true", help="Force a random seed for every generation (overrides sequential seeds).")
    parser.add_argument("-ar", "--aspect_ratio", default=None, help="Override the style aspect ratio (e.g. 16:9, 3:4).")
    parser.add_argument("-of", "--output_format", default=None, help="Override the style output format (jpeg or png).")
    parser.add_argument("--max", action="store_true", help="Target the flux-kontext-max endpoint instead of flux-kontext-pro.")
    parser.add_argument("-t", "--timeout", type=int, default=300, help="Per-job polling timeout in seconds before marking as failed.")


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
    job_tracker = JobTracker()
    pending_jobs_snapshot = job_tracker.describe_pending()
    if pending_jobs_snapshot:
        print(f"Found {len(pending_jobs_snapshot)} pending job(s) in tracker. They will be resumed.")
    else:
        print("No pending jobs detected in tracker.")

    # Set semaphore limit
    semaphore = asyncio.Semaphore(6)
    endpoint_type = "max" if args.max else "pro"

    print(f"Using style: {args.style}")
    print(f"Number of generations per image: {args.count}")
    print(f"Endpoint: flux-kontext-{endpoint_type}")
    print(f"Prompt:\n{prompt}\n")

    async with aiohttp.ClientSession() as session:
        tasks = []
        seen_abs_paths = set()
        for img_path in image_paths:
            print(f"\n=== Processing: {img_path} ===")
            abs_path = os.path.abspath(img_path)
            seen_abs_paths.add(abs_path)
            tasks.append(
                process_image(
                    session,
                    semaphore,
                    api_key,
                    endpoint_type,
                    prompt,
                    seed,
                    aspect_ratio,
                    output_format,
                    random_seed_enabled,
                    img_path,
                    args.count,
                    using_input_dir,
                    job_tracker,
                    args.timeout,
                    allow_new_jobs=True,
                )
            )
        orphaned_images = sorted(
            {
                entry.get("image_path")
                for entry in pending_jobs_snapshot
                if entry.get("image_path") and entry.get("image_path") not in seen_abs_paths
            }
        )
        for orphan_path in orphaned_images:
            print(f"\n=== Resuming pending jobs for: {orphan_path} ===")
            tasks.append(
                process_image(
                    session,
                    semaphore,
                    api_key,
                    endpoint_type,
                    prompt,
                    seed,
                    aspect_ratio,
                    output_format,
                    random_seed_enabled,
                    orphan_path,
                    args.count,
                    False,
                    job_tracker,
                    args.timeout,
                    allow_new_jobs=False,
                )
            )
        if tasks:
            await asyncio.gather(*tasks)
        else:
            print("Nothing to process. Exiting.")


    print("\nAll generations complete. Check the 'output' directory for results.")

if __name__ == "__main__":
    asyncio.run(main())
