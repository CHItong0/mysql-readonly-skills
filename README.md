# mysql-readonly-skills

`mysql-readonly-inspector` 是一个 Codex skill，用于只读连接 MySQL，并执行固定的数据库分析操作：

- 初始化连接配置
- 列出当前账号可见的数据库
- 列出指定数据库下的表
- 查看表结构与索引
- 分页预览表数据

## 目录结构

- `SKILL.md`：skill 主说明
- `agents/openai.yaml`：UI metadata
- `scripts/mysql_readonly.py`：只读 CLI 脚本
- `references/mysql-readonly-reference.md`：参考说明

## 使用方式

在 Codex 中显式调用：

```text
使用 $mysql-readonly-inspector 初始化一个 MySQL 只读连接
使用 $mysql-readonly-inspector 查看 analytics 库里有哪些表
```

也可以直接运行脚本：

```bash
python scripts/mysql_readonly.py init
python scripts/mysql_readonly.py list-databases
python scripts/mysql_readonly.py list-tables --database analytics
python scripts/mysql_readonly.py describe-table --database analytics --table events
python scripts/mysql_readonly.py preview-table --database analytics --table events --page 1 --page-size 50
```

## 注意

- 该 skill 只允许固定的只读操作，不支持自由 SQL。
- 本地连接配置文件会保存明文密码，因此 `.mysql-readonly-inspector.json` 不应提交到仓库。
