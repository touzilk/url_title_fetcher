# URL标题批量获取工具

一个高性能的Python工具，用于批量获取CSV文件中URL的网页标题。

## 功能特点

- ✅ **高性能异步处理** - 支持并发抓取，大幅提升处理速度
- ✅ **智能重试机制** - 自动重试失败的请求
- ✅ **实时进度保存** - 防止数据丢失，支持中断恢复
- ✅ **Windows系统优化** - 针对Windows文件描述符限制优化
- ✅ **多编码支持** - 自动检测CSV文件编码（UTF-8/GBK）
- ✅ **灵活配置** - 支持自定义并发数、超时时间等参数

## 系统要求

- Python 3.6+
- 必需的Python包：
  ```bash
  pip install aiohttp pandas beautifulsoup4
  ```

## 快速开始

### 基本用法

```bash
# 最简单的使用方式
python url_title_fetcher.py 你的文件.csv

# 指定输出文件
python url_title_fetcher.py input.csv -o output.csv
```

### 推荐配置

```bash
# 高效稳定配置（推荐）
python url_title_fetcher.py input.csv -o output.csv -c 30 --save-interval 50

# 保守配置（网络较慢时）
python url_title_fetcher.py input.csv -o output.csv -c 15 --save-interval 30

# 激进配置（网络很好时）
python url_title_fetcher.py input.csv -o output.csv -c 50 --save-interval 100
```

## 命令行参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `input_file` | 输入CSV文件路径 | 必需 |
| `-o, --output` | 输出CSV文件路径 | input_file_with_titles.csv |
| `-c, --concurrent` | 最大并发连接数 | 20 |
| `--url-column` | URL列名 | 网址 |
| `--save-interval` | 每N个URL保存一次进度 | 100 |
| `--chunk-size` | 分块处理大小 | 1000 |
| `--timeout` | 请求超时时间（秒） | 20 |

## CSV文件格式要求

输入CSV文件应包含URL列，默认列名为"网址"。示例：

```csv
序号,网址,备注
1,https://www.baidu.com,搜索引擎
2,https://www.qq.com,腾讯首页
3,https://www.taobao.com,购物网站
```

处理后会添加"网页标题"列：

```csv
序号,网址,备注,网页标题
1,https://www.baidu.com,搜索引擎,百度一下，你就知道
2,https://www.qq.com,腾讯首页,腾讯首页
3,https://www.taobao.com,购物网站,淘宝网 - 淘！我喜欢
```

## 性能优化建议

### Windows系统建议
- 并发数：15-50（具体取决于系统性能）
- 如果出现"too many file descriptors"错误，降低并发数

### 网络环境
- **网络良好**：`-c 50 --timeout 15`
- **网络一般**：`-c 30 --timeout 20`
- **网络较差**：`-c 15 --timeout 30`

### 大文件处理
- 使用较小的保存间隔：`--save-interval 50`
- 增加分块大小：`--chunk-size 2000`

## 数据安全保障

工具提供三重数据保护：

1. **临时文件**：`output_temp.csv` - 实时保存进度
2. **备份文件**：`output_backup.csv` - 定期备份
3. **最终文件**：`output.csv` - 完成后的最终结果

即使程序意外中断，已处理的数据也不会丢失。

## 错误处理

常见错误状态说明：

| 状态 | 说明 |
|------|------|
| `HTTP_404` | 页面不存在 |
| `HTTP_403` | 访问被禁止 |
| `TIMEOUT` | 请求超时 |
| `NO_TITLE_TAG` | 页面无标题标签 |
| `NON_HTML` | 非HTML内容 |
| `CLIENT_ERROR` | 网络连接错误 |

## 使用示例

### 示例1：处理小文件
```bash
python url_title_fetcher.py websites.csv -c 20
```

### 示例2：处理大文件（10万+行）
```bash
python url_title_fetcher.py large_file.csv -o result.csv -c 30 --save-interval 50 --chunk-size 1000
```

### 示例3：网络环境不佳
```bash
python url_title_fetcher.py input.csv -c 10 --timeout 30 --save-interval 20
```

## 性能参考

在典型环境下的处理速度：

- **小文件（<1000行）**：2-5分钟
- **中型文件（1000-10000行）**：10-30分钟
- **大文件（10000+行）**：1-3小时

实际速度取决于：
- 网络速度
- 目标网站响应时间
- 系统性能
- 并发设置

## 注意事项

1. **尊重robots.txt** - 请确保遵守目标网站的爬虫协议
2. **合理设置并发** - 避免对目标服务器造成过大压力
3. **网络礼仪** - 建议在非高峰时段运行大批量任务
4. **备份数据** - 处理重要数据前请备份原文件

## 故障排除

### 常见问题

**Q: 出现"too many file descriptors"错误**
A: 降低并发数，使用 `-c 15` 或更低

**Q: 处理速度很慢**
A: 检查网络连接，适当增加并发数和减少超时时间

**Q: 程序中断后数据丢失**
A: 检查 `*_backup.csv` 和 `*_temp.csv` 文件

**Q: 某些网站无法获取标题**
A: 正常现象，可能是反爬机制或网站问题

## 更新日志

- **v2.0** - 添加实时保存、重试机制、Windows优化
- **v1.0** - 基础异步批量处理功能

## 许可证

MIT License - 可自由使用和修改

## 技术支持

如有问题或建议，请检查：
1. Python版本是否符合要求
2. 依赖包是否正确安装
3. CSV文件格式是否正确
4. 网络连接是否正常