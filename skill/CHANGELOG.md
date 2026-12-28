# agent-governance 更新日志

给已经接入模型的仓库快速判断：自己装的是哪一版、新版改了什么、升级要做什么。
真源在源仓库 `skill/changelog/`；打包后位于产物 `assets/.agov/changelog/` 与目标仓库 `.agov/changelog/`。

## 如何确认当前版本

1. 看 `.agov/INSTALLATION.json` → `package_version`（发布 id，形式 `YYYY-MM-DD.N`，也是 `.agov/changelog/` 的文件名）；
2. 跑 `python .agov/hook/selftest.py`，看用例数（当前 118/118）；
3. 目标仓库用 `.agov/scripts/verify.py --target .` 核对组件摘要与发布 id。

## 如何读更新

- **本次要做什么只看 `.agov/TODO.md`**（安装器按「已处理发布 id → 本次包内发布 id」生成，只列新增发布卡）；
- 需要细节时只打开 TODO 引用的发布卡 `.agov/changelog/<id>.md`；不要通读历史；
- 全量索引：`.agov/changelog/00-索引.md`（安装包内为 `assets/.agov/changelog/00-索引.md`）。

## 条目格式

每个发布一个文件 `<YYYY-MM-DD.N>.md`，按顺序写：改动、升级、验证。
`- 升级：无（…）` 表示下游无需动作（随框架生效，只走验收）；有动作就写可执行的话，安装器会把它生成到 TODO 里。

---
