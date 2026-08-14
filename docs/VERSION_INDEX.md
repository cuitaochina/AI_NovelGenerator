# 文档版本索引

本索引用于快速查看当前文档体系中的关键报告入口与状态说明。

## 当前推荐查看顺序

1. `docs/README.md`
2. `docs/DOCUMENTATION_INDEX.md`
3. `docs/PROJECT_HEALTH_REPORT.md`
4. `docs/FULL_AUDIT_REPORT.md`
5. `docs/archive/root_reports/P0_FIXES_AUDIT_REPORT.md`

## 关键报告入口

| 文档 | 作用 | 当前定位 |
|---|---|---|
| `PROJECT_HEALTH_REPORT.md` | 项目健康度、修复进展、指标变化 | 当前状态参考 |
| `FULL_AUDIT_REPORT.md` | 深度审计结论、证据链、问题分级 | 审计总报告 |
| `P0_FIXES_AUDIT_REPORT.md` | P0/P1 修复细节与验证结果 | 修复记录 |
| `AUDIT_TEMPLATE.md` | 审计输出结构模板 | 方法论约束 |

## 当前有效性提醒

- 所有带日期的审计报告都应视为“审计时点快照”。
- 若与当前代码状态冲突，请以最新代码与运行结果为准。
- 版本索引只负责导航，不替代实际代码核查。

## 文档维护建议

当新增重大修复、架构重构或 UI 改版时，建议同步更新：
- `docs/README.md`
- `docs/DOCUMENTATION_INDEX.md`
- `docs/VERSION_INDEX.md`
- 对应的报告文件
