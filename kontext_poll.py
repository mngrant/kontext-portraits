# This assumes that the `request_id` variable is set.

import time
import os
import requests

# Ensure request_id is set from the previous step
request_id = "02e81dd3-23f6-4224-b569-6a25f77768e2" 

while True:
    time.sleep(1.5)
    result = requests.get(
        'https://api.bfl.ai/v1/get_result',
        headers={
            'accept': 'application/json',
            'x-key': os.environ.get("BFL_API_KEY"),
        },
        params={'id': request_id},
    ).json()
    
    status = result.get("status")
    print(f"Status: {status}")

    if status == "Ready":
        print(f"Result: {result.get('result', {}).get('sample')}")
        break
    elif status not in ["Processing", "Queued"]: 
        print(f"An error or unexpected status occurred: {result}")
        break