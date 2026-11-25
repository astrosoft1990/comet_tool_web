# 🌟 彗星位置计算工具

一个专业的Web应用程序，用于计算和查询彗星的位置信息。该工具基于天文学计算库，提供精确的彗星位置预测功能。

## ✨ 功能特性

### 1. 📍 时间定位彗星
根据指定的时间和地理位置，计算特定彗星在一系列时间点的位置信息。

**参数说明：**
- 彗星名称：例如 `C/2024 G3 (ATLAS)`
- 经纬度：观测地点的地理坐标
- 开始时间：格式为 `YYYYMMDDHH`（如：2025012318）
- 时间步数：计算的时间点数量
- 时间间隔：每小时或每天

### 2. 🌅 日落时段彗星
基于日落/日出时间和地理位置，计算彗星在特定时间段的位置。

**参数说明：**
- 彗星名称：目标彗星的官方名称
- 经纬度：观测地点坐标
- 日期范围：开始和结束日期（格式：YYYYMMDD）
- 时间类型：日落时间或日出时间

### 3. ✨ 最亮彗星查询
查找在指定时间和地点可见的最亮彗星列表。

**参数说明：**
- 经纬度：观测地点坐标
- 时间：查询时间（格式：YYYYMMDDHH）
- 亮度阈值：视星等限制（默认15等）

### 4. 🔍 时段彗星搜索
在指定时间范围内搜索满足条件的彗星。

**参数说明：**
- 经纬度：观测地点坐标
- 时间：搜索时间（格式：YYYYMMDDHH）
- 亮度阈值：视星等限制
- 高度角阈值：最小高度角（默认30度）

## 🚀 快速开始

### 环境要求
- Python 3.8+
- 依赖的天文数据文件：`de421.bsp`、`CometEls.txt`

### 安装步骤

1. **克隆项目**
```bash
git clone <repository-url>
cd comet_tool_web
```

2. **安装依赖**
```bash
pip install -r requirements.txt
```

3. **启动服务**
```bash
python app.py
```

4. **访问应用**
打开浏览器访问：`http://localhost:5000`

## 📊 输出结果

所有功能都会返回包含以下信息的表格：

| 字段 | 说明 | 单位 |
|------|------|------|
| 时间 | 计算时刻 | YYYY-MM-DD HH:MM:SS |
| 彗星名称 | 彗星的官方名称 | - |
| 高度角 | 彗星的地平高度 | 度 |
| 方位角 | 彗星的方位角 | 度 |
| 视星等 | 彗星的亮度 | 等 |
| 赤经 | 天球坐标系赤经 | 时分秒 |
| 赤纬 | 天球坐标系赤纬 | 度分秒 |

## 🎯 使用示例

### API调用示例

**时间定位彗星：**
```bash
curl -X POST http://localhost:5000/api/comet-location-by-time \
  -H "Content-Type: application/json" \
  -d '{
    "comet_name": "C/2024 G3 (ATLAS)",
    "lon": 116.391,
    "lat": 39.904,
    "start_time": "2025012318",
    "time_steps": 10,
    "is_hour": true
  }'
```

**最亮彗星查询：**
```bash
curl -X POST http://localhost:5000/api/brightest-comets-by-time \
  -H "Content-Type: application/json" \
  -d '{
    "lon": 116.391,
    "lat": 39.904,
    "time": "2025041023",
    "mag_threshold": 15
  }'
```

## 🔧 技术架构

- **后端框架**：Flask
- **天文计算**：Skyfield、PyEphem
- **数据处理**：Pandas、NumPy
- **前端技术**：HTML5、CSS3、JavaScript
- **数据源**：Minor Planet Center (MPC)

## 📝 注意事项

1. **时间格式**：所有时间输入都使用北京时间（UTC+8）
2. **网络连接**：首次运行需要联网下载彗星轨道数据
3. **计算精度**：结果精度取决于轨道数据的更新频率
4. **性能优化**：大范围时间查询可能需要较长计算时间

## 🤝 贡献指南

欢迎提交Issue和Pull Request来改进这个项目！

## 📄 许可证

本项目采用MIT许可证 - 查看 [LICENSE](LICENSE) 文件了解详情。

## 🙏 致谢

- [Skyfield](https://rhodesmill.org/skyfield/) - 天文计算库
- [Minor Planet Center](https://www.minorplanetcenter.net/) - 彗星轨道数据
- [PyEphem](https://pyephem.readthedocs.io/) - 天体位置计算

---

**开发者**: 天文爱好者
**最后更新**: 2025年9月24日
