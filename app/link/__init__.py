# -*- coding: utf-8 -*-
"""跨屏协作（WorkOut Link）。

一套鼠标键盘跨越两台电脑，并支持把文件直接拖到屏幕边缘完成跨设备传输。

模块划分::

    protocol.py     线协议（帧编解码 + 消息构造）
    edge.py         边缘检测与坐标映射（纯逻辑）
    win_input.py    Win32 输入注入（SendInput）与光标/屏幕查询
    hooks.py        Win32 低级鼠标/键盘钩子（独立线程 + 消息循环）
    transport.py    TCP 连接（读写线程、心跳、自动重连）
    discovery.py    局域网 UDP 广播发现
    clipboard.py    剪贴板读写（文本 + 文件列表）
    files.py        文件分片传输（进度、校验、断点重传保护）
    drop_target.py  OLE 拖放目标（把文件拖到屏幕边缘即可跨设备发送）
    session.py      会话状态机（LOCAL / FORWARD / INJECT）
    manager.py      Qt 门面（信号、配置、发现、边缘门户窗口）
"""
