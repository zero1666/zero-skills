# 预设 → 维度映射

将 16 个预设风格映射到对应的维度组合。

## 映射表

| 预设 | 肌理 | 情绪 | 字体 | 密度 |
|------|------|------|------|------|
| blueprint | grid | cool | technical | balanced |
| chalkboard | organic | warm | handwritten | balanced |
| corporate | clean | professional | geometric | balanced |
| minimal | clean | neutral | geometric | minimal |
| sketch-notes | organic | warm | handwritten | balanced |
| hand-drawn-edu | organic | macaron | handwritten | balanced |
| watercolor | organic | warm | humanist | minimal |
| dark-atmospheric | clean | dark | editorial | balanced |
| notion | clean | neutral | geometric | dense |
| bold-editorial | clean | vibrant | editorial | balanced |
| editorial-infographic | clean | cool | editorial | dense |
| fantasy-animation | organic | vibrant | handwritten | minimal |
| intuition-machine | clean | cool | technical | dense |
| pixel-art | pixel | vibrant | technical | balanced |
| scientific | clean | cool | technical | dense |
| vector-illustration | clean | vibrant | humanist | balanced |
| vintage | paper | warm | editorial | balanced |

## 预设详情

### blueprint（蓝图）
- **维度**：grid + cool + technical + balanced
- **感觉**：工程级精度、分析性的清晰
- **自动选择关键词**：architecture（架构）、system（系统）、data（数据）、analysis（分析）、technical（技术）

### chalkboard（黑板）
- **维度**：organic + warm + handwritten + balanced
- **感觉**：教室温度、教育氛围
- **自动选择关键词**：classroom（教室）、teaching（教学）、school（学校）、chalkboard（黑板）

### corporate（企业）
- **维度**：clean + professional + geometric + balanced
- **感觉**：商务可信度、机构信赖感
- **自动选择关键词**：investor（投资人）、quarterly（季度）、business（商业）、corporate（企业）

### minimal（极简）
- **维度**：clean + neutral + geometric + minimal
- **感觉**：极致精致感、高管聚焦
- **自动选择关键词**：executive（高管）、minimal（极简）、clean（干净）、simple（简洁）

### sketch-notes（手绘笔记）
- **维度**：organic + warm + handwritten + balanced
- **感觉**：友好学习、亲和教育
- **自动选择关键词**：tutorial（教程）、learn（学习）、education（教育）、guide（指南）、beginner（入门）

### hand-drawn-edu（手绘教育）
- **维度**：organic + macaron + handwritten + balanced
- **感觉**：手绘教育信息图、马卡龙柔色分区
- **自动选择关键词**：hand-drawn（手绘）、infographic（信息图）、diagram（示意图）、process（流程）、onboarding（新人引导）

### watercolor（水彩）
- **维度**：organic + warm + humanist + minimal
- **感觉**：艺术、自然、生活方式
- **自动选择关键词**：lifestyle（生活方式）、wellness（健康）、travel（旅行）、artistic（艺术）

### dark-atmospheric（深色氛围）
- **维度**：clean + dark + editorial + balanced
- **感觉**：电影感、娱乐
- **自动选择关键词**：entertainment（娱乐）、music（音乐）、gaming（游戏）、atmospheric（氛围）

### notion
- **维度**：clean + neutral + geometric + dense
- **感觉**：SaaS 专业感、数据导向
- **自动选择关键词**：saas、product（产品）、dashboard（仪表盘）、metrics（指标）

### bold-editorial（大胆编辑）
- **维度**：clean + vibrant + editorial + balanced
- **感觉**：杂志冲击力、主题演讲张力
- **自动选择关键词**：launch（发布）、marketing（营销）、keynote（主题演讲）、magazine（杂志）

### editorial-infographic（编辑信息图）
- **维度**：clean + cool + editorial + dense
- **感觉**：出版物质量、信息丰富
- **自动选择关键词**：explainer（讲解）、journalism（新闻）、science communication（科学传播）

### fantasy-animation（奇幻动画）
- **维度**：organic + vibrant + handwritten + minimal
- **感觉**：奇幻、叙事
- **自动选择关键词**：story（故事）、fantasy（奇幻）、animation（动画）、magical（魔幻）

### intuition-machine（直觉机器）
- **维度**：clean + cool + technical + dense
- **感觉**：技术简报、双语文档
- **自动选择关键词**：briefing（简报）、academic（学术）、research（研究）、bilingual（双语）

### pixel-art（像素艺术）
- **维度**：pixel + vibrant + technical + balanced
- **感觉**：复古游戏、开发者文化
- **自动选择关键词**：gaming（游戏）、retro（复古）、pixel（像素）、developer（开发者）

### scientific（科学）
- **维度**：clean + cool + technical + dense
- **感觉**：学术精度、研究品质
- **自动选择关键词**：biology（生物）、chemistry（化学）、medical（医学）、scientific（科学）

### vector-illustration（矢量插画）
- **维度**：clean + vibrant + humanist + balanced
- **感觉**：扁平设计、友好创意
- **自动选择关键词**：creative（创意）、children（儿童）、kids（孩子）、cute（可爱）

### vintage（复古）
- **维度**：paper + warm + editorial + balanced
- **感觉**：历史感、传承叙事
- **自动选择关键词**：history（历史）、heritage（传承）、vintage（复古）、expedition（探险）

## 构建自定义组合

当用户选择"自定义维度"时，可任意组合：

- **肌理（Texture，5 种）**：clean、grid、organic、pixel、paper
- **情绪（Mood，6 种）**：professional、warm、cool、vibrant、dark、neutral
- **字体（Typography，5 种）**：geometric、humanist、handwritten、editorial、technical
- **密度（Density，3 种）**：minimal、balanced、dense

可能的组合总数：5 × 7 × 5 × 3 = **525 种独特风格**

## 推荐组合（预设之外）

| 自定义名称 | 肌理 | 情绪 | 字体 | 密度 | 使用场景 |
|-----------|------|------|------|------|---------|
| tech-minimal | clean | neutral | technical | minimal | 开发者主题演讲 |
| warm-editorial | paper | warm | editorial | balanced | 传承品牌 |
| dark-technical | grid | dark | technical | dense | 安全、DevOps |
| playful-clean | clean | vibrant | humanist | balanced | 创业公司、应用 |
