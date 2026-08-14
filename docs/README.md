# 文档阅读指南

本文件用于说明 `docs/` 目录中各文档的阅读顺序、用途分工与当前有效性，避免把历史审计结论误当成实时状态。

## 建议阅读顺序

### 1. 先看总览
- `docs/DOCUMENTATION_INDEX.md`：全量文档导航
- `docs/PROJECT_SUMMARY.md`：项目级摘要

### 2. 再看当前状态
- `docs/PROJECT_HEALTH_REPORT.md`：项目健康与修复度量
- `docs/FULL_AUDIT_REPORT.md`：深度审计总报告
- `docs/archive/root_reports/P0_FIXES_AUDIT_REPORT.md`：P0/P1 修复细节

### 3. 再看使用与开发
- `docs/USER_MANUAL.md`：使用手册
- `docs/DEVELOPMENT.md`：开发指南
- `docs/API_REFERENCE.md`：接口说明
- `docs/DEPLOYMENT.md`：部署文档

## 各文档用途

| 文档 | 用途 | 适合谁看 |
|---|---|---|
| `DOCUMENTATION_INDEX.md` | 文档总导航 | 所有人 |
| `PROJECT_SUMMARY.md` | 项目简介与快速认知 | 新成员、评估者 |
| `PROJECT_HEALTH_REPORT.md` | 修复前后健康度与指标变化 | 开发者、审计者 |
| `FULL_AUDIT_REPORT.md` | 深度审计结论与证据链 | 决策者、技术负责人 |
| `P0_FIXES_AUDIT_REPORT.md` | 具体修复项与验证结果 | 开发者、维护者 |
| `USER_MANUAL.md` | 功能与操作说明 | 最终用户 |
| `DEVELOPMENT.md` | 架构、测试、贡献 | 开发者 |
| `API_REFERENCE.md` | API 与模块接口 | 集成方、开发者 |
| `DEPLOYMENT.md` | 环境、部署、运维 | 运维、DevOps |

## 当前有效性说明

- `FULL_AUDIT_REPORT.md` 和 `PROJECT_HEALTH_REPORT.md` 是**历史快照**，适合判断审计时点的问题与修复轨迹。
- 若源码、UI 或生成流程已更新，请以当前代码和实际运行结果复核其中的具体评分、行号与数量指标。
- `P0_FIXES_AUDIT_REPORT.md` 适合查看“做了什么修复”；`PROJECT_HEALTH_REPORT.md` 更适合看“修复后健康度”。

## 快速定位

- 想看项目当前好坏：先看 `PROJECT_HEALTH_REPORT.md`
- 想看问题为什么被判定为严重：看 `FULL_AUDIT_REPORT.md`
- 想看具体修复方案：看 `P0_FIXES_AUDIT_REPORT.md`
- 想快速上手：看 `USER_MANUAL.md`
- 想了解代码和扩展：看 `DEVELOPMENT.md`

## 备注

如果你是第一次接触这个项目，建议按以下顺序阅读：

1. `DOCUMENTATION_INDEX.md`
2. `PROJECT_SUMMARY.md`
3. `PROJECT_HEALTH_REPORT.md`
4. `FULL_AUDIT_REPORT.md`
5. `USER_MANUAL.md` 或 `DEVELOPMENT.md`
