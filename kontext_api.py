import asyncio
import base64
import os
from io import BytesIO
from typing import Any, Dict, Optional

import aiohttp
from PIL import Image

from job_tracker import JobTracker

API_URL = "https://api.bfl.ai/v1"
USER_AGENT = "blue-magenta-kontext/1.0"


def _resolve_output_path(
    job_tracker: JobTracker,
    out_base: str,
    gen_idx: int,
    count: int,
    output_format: Optional[str],
) -> str:
    """Build a unique output path, taking tracker reservations into account."""
    output_dir = "output"
    os.makedirs(output_dir, exist_ok=True)
    ext = f".{output_format}" if output_format else ".jpg"
    base_name = f"{out_base}_gen{gen_idx+1}" if count > 1 else out_base

    candidate = os.path.join(output_dir, f"{base_name}{ext}")
    suffix = 1
    while os.path.exists(candidate) or job_tracker.output_path_in_use(candidate):
        candidate = os.path.join(output_dir, f"{base_name}_{suffix}{ext}")
        suffix += 1
    return candidate


def encode_image(image_path: str) -> Optional[str]:
    """Load and base64-encode the image file."""
    try:
        image = Image.open(image_path)
    except Exception as exc:
        print(f"Error opening image: {exc}")
        return None

    buffered = BytesIO()
    image = image.convert("RGB")
    image.save(buffered, format="JPEG")
    return base64.b64encode(buffered.getvalue()).decode()


async def generate_and_poll(
    session: aiohttp.ClientSession,
    semaphore: asyncio.Semaphore,
    api_key: str,
    endpoint_type: str,
    prompt: str,
    out_base: str,
    gen_idx: int,
    count: int,
    seed: Optional[int],
    aspect_ratio: Optional[str],
    output_format: Optional[str],
    total_timeout: int,
    job_tracker: JobTracker,
    image_path: str,
    img_str: Optional[str] = None,
    job_entry: Optional[Dict[str, Any]] = None,
) -> bool:
    """Submit (or resume) a generation request and persist progress via the tracker."""
    headers = {
        "accept": "application/json",
        "x-key": api_key,
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }

    async with semaphore:
        job_record = dict(job_entry) if job_entry else {}
        effective_count = job_record.get("count", count)
        generation_prefix = f"[Generation {gen_idx+1}]" if (effective_count and effective_count > 1) else ""
        request_id = job_record.get("request_id")
        normalized_format = job_record.get("output_format", output_format or "jpg")
        output_path = job_record.get("output_path")

        if job_entry:
            if not request_id or not output_path:
                print(f"{generation_prefix} ERROR: Job tracker entry missing request_id or output_path.")
                return False
            seed = job_record.get("seed", seed)
            aspect_ratio = job_record.get("aspect_ratio", aspect_ratio)
            normalized_format = job_record.get("output_format", normalized_format)
        else:
            if img_str is None:
                print(f"{generation_prefix} ERROR: Missing encoded image for new submission.")
                return False

            payload: Dict[str, Any] = {"prompt": prompt, "input_image": img_str}
            if seed is not None:
                payload["seed"] = seed
            if aspect_ratio:
                payload["aspect_ratio"] = aspect_ratio
            if output_format:
                payload["output_format"] = output_format
                normalized_format = output_format

            submit_url = f"{API_URL}/flux-kontext-{endpoint_type}"

            while True:
                try:
                    print(f"{generation_prefix} Submitting request...")
                    async with session.post(submit_url, headers=headers, json=payload, timeout=30) as resp:
                        if resp.status == 429:
                            print(f"{generation_prefix} WARN: Rate limit exceeded. Retrying after short backoff...")
                            await asyncio.sleep(10)
                            continue

                        if resp.status != 200:
                            body = await resp.text()
                            print(f"{generation_prefix} ERROR: Failed to submit request. Status: {resp.status}, Response: {body}")
                            return False
                        response = await resp.json()
                        break
                except asyncio.TimeoutError:
                    print(f"{generation_prefix} ERROR: Request timed out during submission.")
                    return False
                except aiohttp.ClientError as exc:
                    print(f"{generation_prefix} ERROR: Network error during submission: {exc}")
                    return False

            request_id = response.get("id")
            if not request_id:
                print(f"{generation_prefix} ERROR: No request ID returned. Aborting.")
                return False

            output_path = _resolve_output_path(job_tracker, out_base, gen_idx, count, normalized_format)
            job_record = {
                "request_id": request_id,
                "image_path": image_path,
                "generation_index": gen_idx,
                "output_path": output_path,
                "prompt": prompt,
                "seed": seed,
                "aspect_ratio": aspect_ratio,
                "output_format": normalized_format,
                "endpoint_type": endpoint_type,
                "count": count,
            }
            await job_tracker.add_job(job_record)

        print(f"{generation_prefix} Request ID: {request_id}")
        print(f"{generation_prefix} Polling for result...")

        poll_url = f"{API_URL}/get_result"
        params = {"id": request_id}

        start_time = asyncio.get_event_loop().time()
        base_delay = 1.5

        while True:
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > total_timeout:
                print(f"{generation_prefix} ERROR: Polling timed out after {total_timeout} seconds.")
                await job_tracker.update_job(request_id, last_error=f"Timed out after {total_timeout}s")
                return False

            await asyncio.sleep(base_delay)
            base_delay = min(base_delay * 1.2, 20)

            try:
                async with session.get(poll_url, headers=headers, params=params, timeout=30) as poll_resp:
                    if poll_resp.status != 200:
                        if poll_resp.status == 404:
                            print(f"{generation_prefix} WARN: Task not found yet; continuing to poll.")
                        else:
                            body = await poll_resp.text()
                            print(f"{generation_prefix} ERROR: Polling failed. Status: {poll_resp.status}, Response: {body}")
                            await job_tracker.update_job(request_id, last_error=f"Polling failed ({poll_resp.status})")
                        continue
                    result = await poll_resp.json()
            except asyncio.TimeoutError:
                print(f"{generation_prefix} ERROR: Polling request timed out.")
                continue
            except aiohttp.ClientError as exc:
                print(f"{generation_prefix} ERROR: Network issue while polling: {exc}")
                await job_tracker.update_job(request_id, last_error=f"Polling network error: {exc}")
                await asyncio.sleep(3)
                continue

            status = result.get("status")
            print(f"{generation_prefix} Status: {status}")

            if status == "Ready":
                result_url = result.get("result", {}).get("sample")
                if not result_url:
                    print(f"{generation_prefix} ERROR: Result missing sample URL.")
                    await job_tracker.update_job(request_id, last_error="Missing result URL")
                    return False

                save_path = job_record.get("output_path") or output_path or _resolve_output_path(
                    job_tracker,
                    out_base,
                    gen_idx,
                    effective_count or count,
                    normalized_format,
                )

                os.makedirs(os.path.dirname(save_path), exist_ok=True)
                print(f"{generation_prefix} Downloading image to: {save_path}")
                try:
                    async with session.get(result_url, timeout=120) as img_resp:
                        if img_resp.status != 200:
                            print(f"{generation_prefix} ERROR: Download failed with status {img_resp.status}.")
                            await job_tracker.update_job(request_id, last_error=f"Download failed ({img_resp.status})")
                            return False
                        img_bytes = await img_resp.read()
                    with open(save_path, "wb") as fh:
                        fh.write(img_bytes)
                    print(f"{generation_prefix} Image saved successfully.")
                    await job_tracker.mark_status(
                        request_id,
                        "completed",
                        output_path=save_path,
                        last_error=None,
                        result_url=result_url,
                    )
                except asyncio.TimeoutError:
                    print(f"{generation_prefix} ERROR: Download timed out.")
                    await job_tracker.update_job(request_id, last_error="Download timed out")
                    return False
                except aiohttp.ClientError as exc:
                    print(f"{generation_prefix} ERROR: Network error during download: {exc}")
                    await job_tracker.update_job(request_id, last_error=f"Download network error: {exc}")
                    return False

                await asyncio.sleep(1)
                return True

            if status in {"Processing", "Queued", "Pending"}:
                continue
            if status == "Task not found":
                print(f"{generation_prefix} WARN: Task not found; will keep polling.")
                continue

            print(f"{generation_prefix} ERROR: Unexpected status response: {result}")
            await job_tracker.update_job(request_id, last_error=f"Unexpected status: {status}")
            return False
