import os
import json
import getpass

def load_key(keyname):
    file_name = "Keys.json"
    if os.path.exists(file_name):
        with open(file_name,"r") as file:
            Key = json.load(file)
        if keyname in Key and Key[keyname]:
            return Key[keyname]
        else:
            keyval = getpass.getpass("请输入对应的配置信息:").strip()
            Key[keyname] = keyval
            with open(file_name, "w") as file:
                json.dump(Key, file)
            return keyval
    else:
        keyval = getpass.getpass("请输入对应的配置信息:").strip()
        Key = {
            keyname:keyval
        }
        with open(file_name, "w") as file:
                json.dump(Key, file)
        return keyval
    

if __name__ == "__main__":
    if not os.environ.get("DASHSCOPE_API_KEY"):
        os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")
    print(load_key("openai api-key"))

