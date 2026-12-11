import subprocess
import os
import json

# def call_dev_with_prompt(prompt: str) -> str:
#     """
#     将 prompt 写入配置文件，然后调用 dev.py 生成图片
#     """
#     # 定位 ComfyUI 目录
#     base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
#     comfyui_dir = os.path.join(base_dir, "ComfyUI")

#     # 写入 prompt_config.json
#     config_path = os.path.join(comfyui_dir, "prompt_config.json")
#     with open(config_path, "w") as f:
#         json.dump({"prompt": prompt}, f)

#     # 定位 dev.py 路径
#     dev_path = os.path.join(comfyui_dir, "dev.py")

#     # 显式设置 cwd 为 comfyui_dir
#     try:
#         result = subprocess.run(
#             ["python", dev_path],
#             capture_output=True,
#             text=True,
#             check=True,
#             cwd=comfyui_dir  # ✅ 关键修复点！
#         )
#         return result.stdout.strip()
#     except subprocess.CalledProcessError as e:
#         raise RuntimeError(f"调用 dev.py 出错：{e.stderr}")

def call_dev_with_prompt(prompt: str) -> dict:
    """
    调用 dev.py 生成图像，返回图像路径
    """
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    comfyui_dir = os.path.join(base_dir, "ComfyUI")

    config_path = os.path.join(comfyui_dir, "prompt_config.json")
    dev_path = os.path.join(comfyui_dir, "dev.py")

    # 写入 prompt 配置
    with open(config_path, "w") as f:
        json.dump({"prompt": prompt}, f)


    print('debug: {}'.format(dev_path))

    # 调用 dev.py
    try:
        result = subprocess.run(
            ["python", dev_path],
            cwd=comfyui_dir,
            capture_output=True,
            text=True,
            check=True
        )
        image_path_file = os.getenv(
            "COMFYUI_IMAGE_OUTPUT_FILE",
            os.path.join(comfyui_dir, "image_output.txt")
        )

        # 读取文件中的路径
        if os.path.exists(image_path_file):
            with open(image_path_file, "r") as f:
                image_path = f.read().strip()  # 读取路径

            print(f"生成的图像路径：{image_path}")

            return {
                "success": True,
                "image_path": image_path,  # 返回图像路径
            }
        else:
            return {
                "success": False,
                "error": "图像路径文件不存在"
            }

    except subprocess.CalledProcessError as e:
        print("process erroe")
        raise RuntimeError(f"图像生成失败")

    # except Exception as e:
    #     # 捕获并打印其他错误信息
    #     print(f"Error: {str(e)}")
    #     raise RuntimeError(f"未知错误：{str(e)}")
