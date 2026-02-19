from config.load_key import load_key
import os
ZHIPU_API_KEY = load_key('HEFENG_API_KEY')
print(ZHIPU_API_KEY)

# HEFENG_API_KEY = os.getenv("HEFENG_API_KEY")
# if not HEFENG_API_KEY:
#     raise ValueError("HEFENG_API_KEY 未设置，请检查系统环境变量。")