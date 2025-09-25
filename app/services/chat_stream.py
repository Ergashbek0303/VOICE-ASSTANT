import requests
import json

def test_streaming():
    url = "http://10.10.200.171:9005/chat_bot/chat_for_assistant/"
    data = {
        "msg": "o'zbekiston haqida ma'lumot ber",
        "history": ""
    }
    
    response = requests.post(url, json=data, stream=True)
    
    print("Streaming response:")
    for line in response.iter_lines():
        if line:
            line_str = line.decode('utf-8')
            if line_str.startswith('data: '):
                try:
                    json_data = json.loads(line_str[6:])  # Remove 'data: ' prefix
                    if 'content' in json_data:
                        print(json_data['content'], end='', flush=True)
                    elif 'done' in json_data:
                        print("\n\nStreaming completed!")
                        break
                    elif 'error' in json_data:
                        print(f"\nError: {json_data['error']}")
                        break
                except json.JSONDecodeError:
                    print(f"Could not parse: {line_str}")


test_streaming()




