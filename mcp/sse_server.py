from tools_server import mcp_server
#启动MCP服务器
if __name__ == '__main__':
    mcp_server.run(
        transport='sse',  #指定服务器使用的通信协议
        host='127.0.0.1', #指定服务器监听的网络地址
        port=8090,        #指定服务器监听的网络端口
        log_level='debug',#日志级别
        path='/sse'       #指定SSE连接的URL路径
    )