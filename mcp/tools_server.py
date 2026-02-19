from fastmcp import FastMCP
import requests
import os
import sys
import re
from langchain_core.messages import HumanMessage, AIMessage
from langchain_openai import ChatOpenAI

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

#FastMCP是一个用于构建MCP服务的快速开发框架
#创建了一个名为"FastMCP server"的服务，专门用于获取实时天气信息
mcp_server = FastMCP(name="FastMCP server",instructions="获取实时天气")
#工具装饰器:Langgraph推荐使用Langchain的@tool装饰器来定义工具函数。
#@tool装饰器将普通的Python函数快速转换成LangChain Tool,并自动生成工具描述信息和参数schema,便于LLM理解和调用工具
@mcp_server.tool(name='weather_search',description="获取实时天气信息")

def weather_search(query:str) -> str:
    HEFENG_API_KEY = load_key('HEFENG_API_KEY')
    # 定义获取城市ID的工具函数
    def get_LocationID(city: str) -> str:
        """根据城市名称获取对应的Location ID，这是查询天气所必需的"""
        url = "https://mv6r6yc8x9.re.qweatherapi.com/geo/v2/city/lookup"
        
        params = {
            'location': city,
            'key': HEFENG_API_KEY
        }
          # 添加浏览器请求头伪装
        headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        'Accept': 'application/json',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8'
    }
    
        response = requests.get(url, params=params, headers=headers)
        
        print(f"获取城市ID状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.json()
            if 'location' in data and len(data['location']) > 0:
                location_info = data['location']
                city_id = location_info[0]['id']
                print(f"城市: {city}")
                print(f"城市ID: {city_id}")
                return f"城市: {city}, 城市ID: {city_id}"
            else:
                return f"未找到城市: {city} 的ID信息"
        else:
            print(f"请求失败，状态码：{response.status_code}")
            print(f"获取城市url: {response.url}")
            return f"请求失败，状态码：{response.status_code}"

    # 定义获取天气的工具函数
    def get_weather(city_id: str) -> str:
        """根据城市ID获取该城市的详细天气信息"""
        url = "https://mv6r6yc8x9.re.qweatherapi.com/v7/weather/now"
        params = {
            'location': city_id,
            'key': HEFENG_API_KEY
        }
        
        response = requests.get(url, params=params)
        print(f"获取天气状态码: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            weather_info = data['now']
            result = f"""城市ID: {city_id}
                        天气状况: {weather_info['text']}
                        温度: {weather_info['temp']}℃
                        体感温度: {weather_info['feelsLike']}℃
                        相对湿度: {weather_info['humidity']}%
                        降水量: {weather_info['precip']}mm
                        风向: {weather_info['windDir']}
                        风速: {weather_info['windSpeed']}km/h"""
            print(result)
            return result
        else:
            print(f"请求失败，状态码：{response.status_code}")
            return f"请求失败，状态码：{response.status_code}"
    
    def parse_city_name(user_input: str) -> str:
        """使用大模型从用户输入中解析城市名称"""
        prompt = f"""
        请从以下用户输入中提取城市名称。只需要返回城市名称，不要包含其他任何内容。
        
        用户输入: "{user_input}"
        
        请提取城市名称:
        """
        
        response = llm.invoke(prompt)
        city_name = response.content.strip()
        
        # 清理可能的标点符号和多余内容
        city_name = re.sub(r'[^\w\u4e00-\u9fff]', '', city_name)
        
        print(f"解析到的城市名称: {city_name}")
        return city_name
    
    # 主逻辑
    user_input = query
    
    # 解析城市名称
    city_name = parse_city_name(user_input)
    
    # 检查城市名称是否有效
    if not city_name or len(city_name) < 2:
        return {"messages": [HumanMessage(content="无法识别城市名称，请提供有效的城市名")], "type": "weather"}
    
    try:
        tool_result = get_LocationID(city_name)
        
        # 从工具响应中提取城市ID
        city_id_match = re.search(r'城市ID:\s*([^\s,]+)', tool_result)
        if city_id_match:
            city_id = city_id_match.group(1)
            print(f"成功获取城市ID: {city_id}")
            
            # 获取天气信息
            weather_info = get_weather(city_id)
            
            if "失败" not in weather_info and "错误" not in weather_info:
                final_response = f"{city_name}的天气信息：\n{weather_info}"
            else:
                final_response = f"抱歉，无法获取{city_name}的天气信息。请检查城市名称是否正确。"
            return final_response 
        else:
            return f"未找到城市 {city_name} 的天气信息"
            
    except Exception as e:
        print(f"获取天气信息时出错: {e}")
        return {"messages": [HumanMessage(content=f"获取天气信息时发生错误: {str(e)}")], "type": "weather"}
# 测试
# print(weather_search("北京天气如何？"))