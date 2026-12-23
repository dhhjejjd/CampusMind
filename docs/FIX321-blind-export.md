# 盲审展示资产 fail-closed 导出

## 触发问题

第 318 批提供了盲审 profile 和文本扫描，但展示配置、Android 配置与真实场馆目录仍分散维护。原加载器也不读取配置中的 `default`，导出包若不带查询参数仍会落回标准文案。仅对若干公开文件做关键词搜索，无法证明导出的资产只来自中性允许清单，也无法发现归档新增项或内容篡改。

## 改动

- `competition/blind-review/export.py` 只读取 `src/main/webapp/assets/campus-profile.json` 中的 `blind-review` 单档和 `android/assets/profiles/blind-review.json`。两份 profile 必须与已审中性对象完全一致；未知字段、重复 JSON 键、真实学校线索、真实场馆前缀、凭据和隐藏控制符均失败关闭。
- 导出包只含 Web/Android 盲审 profile、代码生成的合成场馆目录、使用说明和清单。场馆 ID 使用 `sample-*`，目录不含真实坐标、摄影素材、外链、地图、账号、数据库或模型。
- 每个内容文件记录 SHA-256；ZIP 使用固定时间、固定顺序和固定权限，`--verify` 同时核对归档字节、成员、清单和外部回执。任何额外成员、修改、截断或旧回执都会拒绝。
- `check.py` 可复查目录或 ZIP，并拒绝不支持的二进制成员、目录项、加密成员、重复/越界路径、超限内容和隐藏控制符。
- `ui/src/campusProfile.ts` 按“显式查询或存储选择 → 配置默认值 → standard”确定 profile。原始配置仍默认 standard；导出的资产包默认 blind-review，显式选择仍可覆盖。
- 回执固定标记 `submissionReady=false`，保留公开代码关联、第三方资产与许可、团队同意与赛题资格、人工视觉与元数据复核四类门禁。该工具不改变或替代 `candidate206.py` 的内部源码候选及其人工阻断项。

## 复核

```sh
python -B competition/test_blind_export.py
node ui/tests/blindProfile321.cjs
npm run typecheck
python -B competition/blind-review/export.py
python -B competition/blind-review/export.py --verify
python -B competition/blind-review/check.py outputs/blind-review/CampusMind-blind-review-assets.zip
```

本地测试覆盖：确定性 ZIP、逐文件摘要、额外成员与截断、真实学校词/域名/场馆前缀/凭据/隐藏控制符、未知字段、归档越界、合成配置消费兼容、CLI 生成与复核，以及 profile 默认值/显式覆盖。`preflight206.py` 在暂存版本副本内再次运行导出与验证。

这些检查只证明当前允许清单和已知文本规则没有命中，不能发现所有图片、录音、元数据、代码风格关联、团队身份或人为改写，也不能认证许可、原创资格或赛题合规。正式交付仍须由负责人完成上述人工门禁。
