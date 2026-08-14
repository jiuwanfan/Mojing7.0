# MoJing 7.0

MoJing 是一套运行在本机的网页版创意工作台，包含 AI 工作流和纯本地无限画布。

- 工作流：连接文本、图片和视频节点，调用用户自己配置的 API。
- 无限画布：本地绘制、整理、标注、保存和导出，不调用 AI 接口。
- 本地图库：管理生成结果和导入画布的本地素材。

## Normal Use

From the project folder, run the one-time release build:

```bat
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File scripts\build-release.ps1
```

After the build completes, double-click `MoJing.exe` in the project directory. The formal launcher is a Windows GUI executable with the MoJing icon. It starts the local Python services directly and does not use a PowerShell shortcut, `ExecutionPolicy Bypass`, VBS, or a hidden command window during normal startup.

The launcher starts the local backend and opens:

```txt
http://127.0.0.1:8000
```

Open Settings, fill in the API base URL and API key, then save.

API 配置只供工作流使用；使用无限画布不需要填写 API Key。

To stop the local backend, double-click `Stop-MoJing.bat`.

`Start-MoJing.bat` and `Start-MoJing.vbs` are compatibility aliases that only open `MoJing.exe`. No desktop shortcut is created.

Packaged and portable releases automatically store runtime data under `%LOCALAPPDATA%\MoJing\data`. No command-line argument is required. You can replace or move the extracted program folder without overwriting existing user data.

### Windows portable release

1. Download `MoJing-<version>-win-x64-portable.zip` from GitHub Releases.
2. Fully extract the ZIP to a normal folder. Do not run `MoJing.exe` from inside the ZIP preview.
3. Double-click `MoJing.exe`.
4. User canvases, gallery assets, settings, and logs are stored in `%LOCALAPPDATA%\MoJing\data`.

To upgrade, close MoJing and replace the extracted program folder with the newer version. The user data directory is preserved. Back up `%LOCALAPPDATA%\MoJing\data` before a major upgrade.

The API connection is shared, but each node keeps its own model:

- GPT Image: `gpt-image-2`
- Gemini: `gemini-2.5-flash-lite`
- NanoBanana: `NanoBanana2`
- NanoBanana Pro: `NanoBanana Pro`
- Reference image analysis: `gemini-2.5-flash`
- GPT Image reference-image endpoint: `/images/edits`

If a provider uses different model names, open Advanced Model Settings in the API settings panel and adjust only those model names.
If GPT Image reference images do not affect output, make sure the provider supports the configured edit endpoint.

## Runtime Data

User data is stored under:

```txt
data/
  config/
  db/
  inputs/
  outputs/
  logs/
```

Older runtime data from `app/backend/db`, `app/backend/inputs`, `app/backend/outputs`, and `app/backend/api_config.json` is copied into `data` automatically when the new data location is empty.

### Backup and upgrade

关闭 MoJing 后备份完整的 `data` 目录即可保留工作流、画布、图库索引、输入文件和输出文件。覆盖升级前建议先完成一次备份；不要只复制数据库文件，否则画布引用的本地素材可能缺失。

无限画布会在内容变化后自动保存，顶部状态会显示“正在保存”“所有更改已保存”或错误信息。导出 PNG 不会替代画布文档备份。

## Development

Frontend:

```bat
cd app\frontend
npm install
npm run build
```

Backend:

```bat
cd app\backend
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

Full self-check:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\self-check.ps1
```

The release build creates `.venv`, installs the locked backend dependencies, runs `npm ci`, and writes the production frontend to `app\frontend\dist`.

## Release checklist

发布前至少完成：

1. 运行 `scripts\self-check.ps1`，确认前端构建、后端导入和全部后端测试通过。
2. 从首页分别进入工作流和无限画布，检查保存、重启恢复、图库、回收站与 PNG 导出。
3. 在全新数据目录中启动一次，再用已有数据目录执行一次覆盖升级验证。
4. 确认提交中不包含 `.env`、API Key、`data`、`.audit` 或用户图片。
5. 校验便携包旁的 `.sha256` 文件，并确认压缩包中不包含 `data`、`.env`、日志、数据库、`node_modules` 或 `.venv`。
