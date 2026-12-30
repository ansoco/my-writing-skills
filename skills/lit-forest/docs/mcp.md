# 可选的引文追踪 MCP

独立脚本和 MCP 共用同一个 run_trace。仅需命令行时无需本页。MCP 提供 semantic_scholar_citation_tree，主题检索继续用 search.py。

在安装后的 lit-forest 目录中为服务单独准备环境。示例用 Python 3.12 和 mcp 1.x。不要把虚拟环境打进分发包。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install "mcp>=1.10,<2"
.venv/bin/python -c "from pathlib import Path; import sys; print(sys.executable); print(Path('scripts/citation_tree.py').resolve())"
```

Windows 可用 `py -3.12`，虚拟环境解释器为 `.venv\Scripts\python.exe`。把上述两行绝对路径分别作为宿主的 command 和 args 第一项，第二项为 --mcp，传输方式为 stdio。无需固定工作目录。以下是 TOML 示例，替换占位符后使用。

```toml
[mcp_servers.citation_tree]
command = '<虚拟环境解释器>'
args = ['<citation_tree.py 的绝对路径>', '--mcp']
```

不要覆盖同名配置。按宿主方式重载，在工具列表确认 semantic_scholar_citation_tree。用裸 DOI 数组 dois，direction 取 citations 或 references。首次调用用 depth=1。有需要时由宿主安全注入环境变量。移动目录后更新路径。服务不可用时用独立 CLI，不必暂停调研。
