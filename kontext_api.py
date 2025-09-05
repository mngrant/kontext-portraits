import os
import asyncio
import aiohttp
import base64
from PIL import Image
from io import BytesIO

API_URL = "https://api.bfl.ai/v1"

def encode_image(image_path):
    """Load and base64-encode the image file."""
    try:
        image = Image.open(image_path)
    except Exception as e:
        print(f"Error opening image: {e}")
        return None
    buffered = BytesIO()
    image.save(buffered, format="JPEG")
    return base64.b64encode(buffered.getvalue()).decode()

async def generate_and_poll(session, semaphore, api_key, endpoint_type, img_str, prompt, out_base, gen_idx=0, count=1, seed=None, aspect_ratio=None, output_format=None, total_timeout=300):
    """Submit a generation request and poll for the result with exponential backoff."""
    headers = {
        'accept': 'application/json',
        'x-key': api_key,
        'Content-Type': 'application/json',
    }
    payload = {
        'prompt': prompt,
        'input_image': img_str,
    }
    if seed:
        payload['seed'] = seed
    if aspect_ratio:
        payload['aspect_ratio'] = aspect_ratio
    if output_format:
        payload['output_format'] = output_format
        
    url = f'{API_URL}/flux-kontext-{endpoint_type}'
    
    generation_prefix = f"[Generation {gen_idx+1}]" if count > 1 else ""

    async with semaphore:
        try:
            print(f"{generation_prefix} Submitting request...")
            async with session.post(url, headers=headers, json=payload, timeout=30) as resp:
                if resp.status == 429:
                    print(f"{generation_prefix} WARN: Rate limit exceeded. Retrying after 10 seconds...")
                    await asyncio.sleep(10)
                    return await generate_and_poll(session, semaphore, api_key, endpoint_type, img_str, prompt, out_base, gen_idx, count, seed, aspect_ratio, output_format, total_timeout)
                
                if resp.status != 200:
                    print(f"{generation_prefix} ERROR: Failed to submit request. Status: {resp.status}, Response: {await resp.text()}")
                    return
                response = await resp.json()
        except asyncio.TimeoutError:
            print(f"{generation_prefix} ERROR: Request timed out.")
            return

    request_id = response.get("id")
    if not request_id:
        print(f"{generation_prefix} ERROR: No request ID returned. Exiting.")
        return

    print(f"{generation_prefix} Request ID: {request_id}")
    print(f"{generation_prefix} Polling for result...")

    poll_url = f'{API_URL}/get_result'
    params = {'id': request_id}
    
    start_time = asyncio.get_event_loop().time()
    base_delay = 1.5
    while True:
        if asyncio.get_event_loop().time() - start_time > total_timeout:
            print(f"{generation_prefix} ERROR: Polling timed out after {total_timeout} seconds.")
            return

        await asyncio.sleep(base_delay)
        base_delay = min(base_delay * 1.2, 20) # Exponential backoff with a max delay of 20 seconds
        
        try:
            async with session.get(poll_url, headers=headers, params=params, timeout=30) as poll_resp:
                if poll_resp.status != 200:
                    if poll_resp.status == 404:
                        print(f"{generation_prefix} WARN: Task not found. It might still be processing. Retrying...")
                    else:
                        print(f"{generation_prefix} ERROR: Polling failed. Status: {poll_resp.status}, Response: {await poll_resp.text()}")
                    continue
                result = await poll_resp.json()
        except asyncio.TimeoutError:
            print(f"{generation_prefix} ERROR: Polling request timed out.")
            continue

        status = result.get("status")
        print(f"{generation_prefix} Status: {status}")

        if status == "Ready":
            result_url = result.get('result', {}).get('sample')
            if result_url:
                output_dir = "output"
                os.makedirs(output_dir, exist_ok=True)
                base = out_base
                ext = f".{output_format}" if output_format else ".jpg"
                if count > 1:
                    base = f"{base}_gen{gen_idx+1}"
                save_name = os.path.join(output_dir, f"{base}{ext}")
                i = 1
                while os.path.exists(save_name):
                    save_name = os.path.join(output_dir, f"{base}_{i}{ext}")
                    i += 1
                
                print(f"{generation_prefix} Downloading image to: {save_name}")
                try:
                    async with session.get(result_url, timeout=120) as img_resp:
                        if img_resp.status != 200:
                            print(f"{generation_prefix} ERROR: Failed to download image. Status: {img_resp.status}")
                            return
                        img_data = await img_resp.read()
                    with open(save_name, "wb") as f:
                        f.write(img_data)
                    print(f"{generation_prefix} Image saved successfully.")
                except asyncio.TimeoutError:
                    print(f"{generation_prefix} ERROR: Image download timed out.")
            else:
                print(f"{generation_prefix} ERROR: No result URL found.")
            await asyncio.sleep(1) # Add a 1-second delay after a job is complete
            return
        elif status in ["Processing", "Queued", "Pending"]:
            continue
        elif status == "Task not found":
            print(f"{generation_prefix} WARN: Task not found. It might still be processing. Retrying...")
            continue
        else:
            print(f"{generation_prefix} ERROR: Unexpected status or error: {result}")
            return
