import base64

import requests

import cv2


class BigModel:
    def __init__(self, key):
        self.key = key
        self.prompt = """
        请检测这张图片中，电池是否有掉皮等缺陷问题,如果是，则回复y，如果不是，则回复n
        注意：只能回复（y/n） 
        """

    def quary(self, image):
        base_url = "ai.burncloud.com"
        if image is None or image.size == 0:
            print("错误：输入图像为空")
            return None

        try:
            mime_type = "image/jpeg"

            success, buffer = cv2.imencode(".jpg", image)
            if not success:
                raise ValueError("图像编码失败")
            encoded_image_data = base64.b64encode(buffer).decode("utf-8")

        except Exception as e:
            print(f"错误：编码图片时发生问题：{e}")
            return None
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": self.prompt},
                        {
                            "inline_data": {
                                "mime_type": mime_type,  # 使用猜测到的MIME类型
                                "data": encoded_image_data,
                            }
                        },
                    ]
                }
            ]
        }

        # 3. 准备API请求的URL
        api_url = f"https://{base_url}/v1beta/models/gemini-2.5-flash:generateContent?key={self.key}"

        # 4. 发送HTTP POST请求
        # print(f"正在向 Gemini API ({api_url}) 发送请求...")
        try:
            headers = {"Content-Type": "application/json"}  # requests库通常会自动处理
            response = requests.post(api_url, headers=headers, json=payload)
            response.raise_for_status()  # 如果请求失败（例如4xx或5xx状态码），则抛出HTTPError

            # 使用json.dumps美化输出，ensure_ascii=False允许打印非ASCII字符
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]
        except requests.exceptions.HTTPError as http_err:
            print(f"HTTP错误：{http_err}")
            print(f"响应状态码：{http_err.response.status_code}")
            print(f"响应体：{http_err.response.text}")
        except requests.exceptions.ConnectionError as conn_err:
            print(f"连接错误：{conn_err}")
        except requests.exceptions.Timeout as timeout_err:
            print(f"请求超时：{timeout_err}")
        except requests.exceptions.RequestException as req_err:
            print(f"请求发生错误：{req_err}")
        except Exception as e:
            print(f"发生未知错误：{e}")
