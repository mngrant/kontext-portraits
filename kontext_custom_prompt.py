import os
import sys
import asyncio
import aiohttp
import base64
from PIL import Image
from io import BytesIO

HELP_TEXT = """
Kontext Custom Prompt Image Generator
------------------------------------
Usage:
    python kontext_custom_prompt.py <input_image_path> <prompt_or_prompt_file> [--max]

Arguments:
    <input_image_path>        Path to the input image file (JPEG or PNG)
    <prompt_or_prompt_file>   Prompt string or path to a .txt file containing the prompt
    --max                     (Optional) Use the "max" endpoint instead of the default "pro"

Environment:
    Set your API key in the environment variable BFL_API_KEY

Output:
    Image will be saved in the 'output' directory with the original basename and .jpg extension.

Example:
    python kontext_custom_prompt.py myphoto.jpg "A portrait of a person smiling in a forest"
    python kontext_custom_prompt.py myphoto.jpg myprompt.txt --max
"""

def print_header():
    print("="*60)
    print("Kontext Custom Prompt Image Generator")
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

def get_prompt(prompt_arg):
    """Return prompt string from direct input or file."""
    if os.path.isfile(prompt_arg):
        with open(prompt_arg, "r", encoding="utf-8") as f:
            return f.read().strip()
    return prompt_arg

async def generate_and_poll(img_str, prompt, session, api_key, url, out_base):
    headers = {
        'accept': 'application/json',
        'x-key': api_key,
        'Content-Type': 'application/json',
    }
    payload = {
        'prompt': prompt,
        'input_image': img_str,
    }
    print("\nSubmitting request...")
    async with session.post(url, headers=headers, json=payload) as resp:
        response = await resp.json()
    request_id = response.get("id")
    if not request_id:
        print("ERROR: No request ID returned. Exiting.")
        return

    print(f"Request ID: {request_id}")
    print("Polling for result...")

    poll_url = 'https://api.bfl.ai/v1/get_result'
    params = {'id': request_id}
    while True:
        await asyncio.sleep(1.5)
        async with session.get(poll_url, headers=headers, params=params) as poll_resp:
            result = await poll_resp.json()
        status = result.get("status")
        print(f"Status: {status}")
        if status == "Ready":
            result_url = result.get('result', {}).get('sample')
            if result_url:
                output_dir = "output"
                os.makedirs(output_dir, exist_ok=True)
                save_name = os.path.join(output_dir, f"{out_base}.jpg")
                i = 1
                while os.path.exists(save_name):
                    save_name = os.path.join(output_dir, f"{out_base}_{i}.jpg")
                    i += 1
                print(f"Downloading image to: {save_name}")
                async with session.get(result_url) as img_resp:
                    img_data = await img_resp.read()
                with open(save_name, "wb") as f:
                    f.write(img_data)
                print("Image saved successfully.")
            else:
                print("ERROR: No result URL found.")
            break
        elif status in ["Processing", "Queued", "Pending"]:
            continue
        else:
            print(f"ERROR: Unexpected status or error: {result}")
            break

async def main():
    print_header()
    if len(sys.argv) < 3 or sys.argv[1] in ("-h", "--help"):
        print(HELP_TEXT)
        sys.exit(0)

    input_image_path = sys.argv[1]
    prompt_arg = sys.argv[2]
    use_max = "--max" in sys.argv

    api_key = os.environ.get("BFL_API_KEY")
    if not api_key:
        print("ERROR: BFL_API_KEY environment variable not set.")
        print("Set your API key with: export BFL_API_KEY=your_key_here")
        sys.exit(1)

    endpoint_type = "max" if use_max else "pro"
    url = f'https://api.bfl.ai/v1/flux-kontext-{endpoint_type}'

    prompt = get_prompt(prompt_arg)
    print(f"Input image: {input_image_path}")
    print(f"Endpoint: {url}")
    print(f"Prompt:\n{prompt}\n")

    out_base = os.path.splitext(os.path.basename(input_image_path))[0]
    img_str = encode_image(input_image_path)
    async with aiohttp.ClientSession() as session:
        await generate_and_poll(img_str, prompt, session, api_key, url, out_base)
    print("\nGeneration complete. Check the 'output' directory for results.")

if __name__ == "__main__":
    import aiohttp
    asyncio.run(main())
