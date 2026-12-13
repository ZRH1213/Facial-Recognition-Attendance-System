# FacePass 人脸签到系统

手机网页 + FastAPI + OpenCV YuNet/SFace + PostgreSQL。注册时填写姓名、学号、院系并上传标准人脸照片；签到时不输入身份信息，服务器自行检索人脸并返回结果。管理员登录后可管理照片库和查看记录。

**华为云部署从零开始：**[打开华为云专用教程](HUAWEI_CLOUD_GUIDE.md)。第一次提交材料见[设计文档](DESIGN.md)；团队成员姓名与学号保留待填位置。本仓库不提交真实人脸照片、运行数据库、密码和 ONNX 模型文件。

## 功能与权限

| 功能 | 权限 | 结果 |
| --- | --- | --- |
| 人员注册 | 默认公开，可关闭 | 填写姓名、学号、院系，上传单人标准照；学号唯一。管理员登录后也可录入。 |
| 拍照签到 | 无需登录 | 手机只上传照片；服务器检索已启用人员并标记当天签到。 |
| 重复签到 | 无需登录 | 同一人同一天只计一次有效签到，后续尝试显示“今天已经签到”。 |
| 未录入人员 | 无需登录 | 检测到人脸但没有匹配人员时，返回“未识别”并记录尝试。 |
| 照片库管理 | 管理员登录 | 查看照片，更换标准照，启用或停用人员。 |
| 签到记录与统计 | 管理员登录 | 查看最近 200 次尝试、当天有效签到人数等。 |
| 注销 | 管理员登录 | 清除会话，之后无法访问受保护接口。 |

**“未检测到人脸”与“未录入人员”不同：**前者发生在检测阶段，返回 422，不会写入签到尝试；后者已经检测到脸，但相似度不足，会写入 `unknown` 记录。

## 架构与工作流程

```mermaid
flowchart LR
    A[手机网页] -->|照片| B[FastAPI / Uvicorn]
    B --> C[YuNet 检测]
    C --> D[SFace 对齐与 128 维编码]
    D --> E[有效人员向量检索]
    E --> F[(PostgreSQL)]
    G[管理员网页] -->|登录 / 管理 / 查记录| B
    B -->|成功 / 重复 / 未识别| A
```

注册时保存人员信息、标准照片和归一化特征向量。签到时不使用设备 ID，也不要求客户端提交姓名或学号；服务器在有效人员向量中计算余弦相似度，取最高分。数据库通过 `(person_id, day)` 唯一约束避免并发请求重复计数。每个 Web worker 限制同时推理数，队列超时返回 503；公开接口按 IP 限频。具体设计见 [DESIGN.md](DESIGN.md)。

## 目录

```text
Facial-Recognition-Attendance-System/
├─ app/main.py             后端 API、数据库、人脸检索
├─ app/static/             手机页面
├─ models/                 下载脚本生成的 ONNX 模型；不提交到 Git
├─ download_models.py      下载并校验模型
├─ docker-compose.yml      云端 Web + PostgreSQL
├─ HUAWEI_CLOUD_GUIDE.md   华为云账号、ECS、EIP、安全组与部署教程
├─ DESIGN.md               第一次提交简要设计文档
└─ .env.example            配置模板；实际 .env 不提交
```

## A. 在 Windows 本机先跑通

1. 安装 **Python 3.11 64 位**。安装时勾选 “Add Python to PATH”。打开 PowerShell，执行 `py -3.11 --version` 确认。
2. 在 PowerShell 中获取项目并安装依赖：

   ```powershell
   git clone https://github.com/ZRH1213/Facial-Recognition-Attendance-System.git
   cd Facial-Recognition-Attendance-System
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.example .env
   notepad .env
   ```

3. 在打开的 `.env` 中修改 `ADMIN_PASSWORD`、`DB_PASSWORD`、`SESSION_SECRET`。`SESSION_SECRET` 至少 32 字符，可用以下命令生成并复制结果。不要把 `.env` 上传到公开仓库。

   ```powershell
   py -3.11 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

4. 下载模型并启动。源码仓库不包含模型；脚本从 OpenCV Zoo 获取 YuNet 与 SFace ONNX 文件并校验 SHA-256（约数十 MB，需要能访问 GitHub）。若服务器下载慢，可在本机下载后用 `scp` 传入服务器的 `models/` 目录，再在服务器运行脚本校验。

   ```powershell
   .\.venv\Scripts\python.exe download_models.py
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

5. 电脑浏览器打开 `http://127.0.0.1:8000`。也可在同一 Wi-Fi 下用手机打开 `http://电脑局域网IP:8000`。电脑 IP 可用 `ipconfig` 查看；若无法访问，在 Windows 防火墙中允许 Python 的 8000 端口。模型加载完成后，访问 `http://127.0.0.1:8000/api/health` 应看到 `"ok":true`。

6. 页面上依次测试：人员注册 → 拍照签到 → 管理后台登录 → 查看照片和签到记录 → 注销。管理员账号是 `.env` 中的 `ADMIN_USERNAME`，密码是首次启动时设置的 `ADMIN_PASSWORD`。首次创建后，单纯改 `.env` 不会更改数据库中已有的管理员密码。

> 本机默认使用 SQLite，数据在 `data/checkin.db`，标准照片在 `data/photos/`。请勿把真实人脸照片和 `.env` 发到公开仓库。

**Linux 本机运行：**在项目目录执行 `python3.11 -m venv .venv`、`./.venv/bin/pip install -r requirements.txt`、`cp .env.example .env`，修改 `.env` 的管理员密码和会话密钥后，执行 `./.venv/bin/python download_models.py` 与 `./.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`。按 `Ctrl+C` 停止。

## B. 部署到华为云公网 IP

请按 [华为云从零部署教程](HUAWEI_CLOUD_GUIDE.md)逐节操作。它包含账号注册与实名认证、可选学生认证、购买中国香港 ECS 与 EIP、配置 VPC/安全组、Windows SSH、安装 Docker、从 GitHub 拉取源码、准备模型、启动服务、手机验收、数据库截图和结束计费步骤。若已购买中国大陆服务器，先看教程第 11 节的备案说明。

已有 Docker 和公网 IP 的 ECS 可从以下命令开始；**先编辑 `.env` 中的密码与随机会话密钥**：

```bash
cd /root
git clone https://github.com/ZRH1213/Facial-Recognition-Attendance-System.git face-checkin
cd /root/face-checkin
python3 download_models.py
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
nano .env
chmod 600 .env
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
curl -fsS http://127.0.0.1:8000/api/health
```

模型下载失败时，可在 Windows 项目目录运行 `.\.venv\Scripts\python.exe download_models.py`，然后使用 `scp .\models\*.onnx "root@公网IP:/root/face-checkin/models/"` 上传，最后在服务器重新运行 `python3 download_models.py`，应显示两行 `OK`。更新源码用 `git pull --ff-only` 后执行 `sudo docker compose up -d --build web`；只修改 `.env` 时执行 `sudo docker compose up -d --force-recreate web`。

## C. 三个主要演示场景

准备**两名自愿参与的测试者 A 和 B**。A 的标准照与签到照应来自不同拍摄时刻；B 不录入。不要用网络名人照片或未经同意的同学照片。

1. **注册并录入信息：** 手机打开公网地址 →“人员注册” → 输入 A 的姓名、学号和院系 → 拍摄一张清晰正面照 →“完成注册”。看到“注册成功”。管理员登录后，在照片库看到 A 的信息和照片。
2. **已录入人员签到：** 切到“拍照签到” → A 现场重新拍照 →“识别人脸并签到”。看到“A 签到成功”。再拍一次，应看到“A 今天已经签到”；管理员后台“今日成功签到”仍只增加 1。
3. **未录入人员签到：** B 现场拍照上传。应看到“未识别到已录入人员”；管理员后台的最近记录出现“未识别”，而有效签到人数不变。

如果 A 被判定未识别：换清晰、正面、无遮挡的标准照和签到照；在管理后台使用“更换照片”更新标准照。演示默认 `FACE_DETECTION_SCORE_THRESHOLD=0.60`、`MATCH_THRESHOLD=0.40`。前者控制能否检测到脸，后者控制检测到的脸是否匹配已录入人员；降低后者会增加误识风险。修改 `.env` 后重新创建 Web 容器再测。不要通过提前录入 B 的照片制造“未录入”演示。

## D. 课程三次提交与截图

### 第一次：简要设计文档

1. 打开 [DESIGN.md](DESIGN.md)，填入全部成员姓名、学号、分工，删除空行。
2. 按课程平台要求转成 PDF 或直接提交 Markdown。必须保留架构、模型选择、签到流程、高并发方案。

### 第二次：前后端连通框架

需要演示注册、登录、注销、拍照上传。建议截以下画面：

- 手机端“人员注册”填写信息和标准照的页面。
- 手机端注册成功反馈。
- 管理员登录页与登录后的照片库。
- 注销后重新出现管理员登录页。
- 手机端“拍照签到”照片预览和上传结果。
- 云服务器数据库新增人员的终端截图。执行下面的命令，截图中保留 `psql` 输出及服务器命令行：

  ```bash
  cd /root/face-checkin
  sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT student_no,name,department,active,created_at FROM people ORDER BY created_at DESC LIMIT 10;'
  ```

### 第三次：完整签到与记录

建议截以下画面：

- A 签到成功反馈；A 再次签到显示“今天已经签到”。
- B 未录入时的“未识别”反馈。
- 管理员后台的三个统计数字和最近签到记录。
- 云服务器 `attendance` 和 `attempts` 数据库变化。执行：

  ```bash
  cd /root/face-checkin
  sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT p.student_no,p.name,a.day,a.checked_at FROM attendance a JOIN people p ON p.id=a.person_id ORDER BY a.checked_at DESC LIMIT 10;'
  sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT id,status,person_id,similarity,created_at FROM attempts ORDER BY id DESC LIMIT 10;'
  ```

截图不要暴露 `.env`、管理员密码或真实学生的敏感信息。可用同意参与的测试数据，必要时打码。每次提交还应按老师要求附上代码压缩包、运行地址及演示说明。

## E. 常见问题

| 现象 | 检查方法 |
|---|---|
| 模型下载校验失败 | 确保能访问 OpenCV Zoo；删除 `models/*.part` 后重试。不要使用只有一百多字节的 Git LFS 指针文件。 |
| 手机打不开公网地址 | 检查服务 `docker compose ps`、安全组 TCP 8000、UFW 规则和公网 IP。 |
| 上传提示没有人脸 | 这是检测阶段没有找到人脸，与“未录入人员”不同。先看页面照片预览是否正常，换一张清晰的 JPG/PNG 单人近照，避免逆光、口罩、过度美颜。新版后端检测分数阈值降为 0.60，并会尝试常见旋转方向；更新代码后需要重建 Web 容器。若注册照片也总失败，检查运行中的容器是否已更新。 |
| 识别较慢或返回 503 | CPU 推理已排队；稍后重试。可提高云主机 CPU 或增加 Web worker 数量，但需预留内存。 |
| 管理员密码修改后无效 | 管理员密码在首次启动时写入数据库；请保留初始密码，或在测试环境清空数据库后重新初始化。**清空数据库会删除全部人员和签到记录。** |
| Windows 运行 `uvicorn` 报错 | 确认在项目根目录执行，且使用 `.venv\Scripts\python.exe -m uvicorn ...`。 |

## F. 技术与隐私边界

- 这是课程演示系统。它没有活体检测或学籍身份核验，照片翻拍和冒名注册需要额外机制防护。
- 公开注册默认开启以满足演示，演示后可关闭；管理员操作需要登录。照片只有管理员登录后能通过 API 查看。
- 服务器保存标准照片和 128 维特征，不保存签到时上传的原始照片；未识别尝试只保存时间与相似度。演示结束请根据参与者约定删除测试数据。
- 当前 1:N 检索适合小到中等课程名单；具体吞吐受 CPU、照片尺寸和人员数量影响，需要在目标云主机上实测。

## G. 配置项说明

配置模板在 [.env.example](.env.example)。实际 `.env` 不提交到 Git。Docker Compose 使用模板中的 `DB_PASSWORD`、`ADMIN_USERNAME`、`ADMIN_PASSWORD` 等值；本机 Python 默认使用 SQLite，Compose 则将 `DATABASE_URL` 覆盖为 PostgreSQL 连接地址。

| 名称 | 演示默认值 | 作用 |
| --- | --- | --- |
| `ADMIN_USERNAME` | `admin` | 管理员账号。 |
| `ADMIN_PASSWORD` | 模板占位值 | 首次启动时写入数据库；部署前改成强密码。以后单独修改 `.env` 不会重置已有管理员密码。 |
| `DB_PASSWORD` | 模板占位值 | PostgreSQL 密码，部署前修改；建议只用字母和数字，以免破坏连接 URL。 |
| `SESSION_SECRET` | 模板占位值 | 会话签名密钥，至少 32 字符；部署前随机生成。 |
| `ALLOW_PUBLIC_REGISTRATION` | `true` | 演示时公开注册；演示后可改为 `false`。 |
| `FACE_DETECTION_SCORE_THRESHOLD` | `0.60` | YuNet 判定画面有人脸的分数门槛。 |
| `MATCH_THRESHOLD` | `0.40` | 已检测人脸与库中人员的余弦相似度门槛。 |
| `PUBLIC_REQUESTS_PER_MINUTE` | `20` | 每 IP 每分钟公开请求限制。 |
| `INFERENCE_WAIT_SECONDS` | `3` | 推理队列等待超时。 |
| `TIMEZONE` | `Asia/Shanghai` | 每日签到的日期界限。 |
| `COOKIE_SECURE` | `false` | 配置 HTTPS 后改为 `true`。 |

降低检测门槛可能带来误检；降低匹配门槛可能把未录入人员误认成已录入人员。修改 `.env` 后执行 `sudo docker compose up -d --force-recreate web`，再用两名不同人员的照片验证。

## H. API 与数据库

服务运行后可打开 `/docs` 查看 FastAPI 交互式接口文档。管理员读写接口有会话校验，写入接口还要求页面提交 `X-Requested-With: FaceCheckin` 请求头。

| 方法和路径 | 登录 | 用途 |
| --- | --- | --- |
| `GET /api/health` | 否 | 模型健康状态。 |
| `POST /api/register` | 否，公开注册开启时 | 注册人员及标准照。 |
| `POST /api/checkin` | 否 | 仅上传照片，返回 `accepted`、`duplicate` 或 `unknown`。 |
| `POST /api/login`、`POST /api/logout` | 登录无需；注销需要 | 管理员会话。 |
| `GET /api/admin/people` | 是 | 照片库人员列表。 |
| `GET /api/admin/people/{id}/photo` | 是 | 查看标准照片。 |
| `POST /api/admin/people/{id}/photo` | 是 | 更换标准照片并重新编码。 |
| `PATCH /api/admin/people/{id}/active` | 是 | 启用或停用人员。 |
| `GET /api/admin/records`、`GET /api/admin/stats` | 是 | 签到尝试和统计。 |

数据库包括 `admins`（管理员）、`people`（人员与特征向量）、`attendance`（有效签到）、`attempts`（所有通过人脸检测的尝试）、`registry_state`（人脸库版本）。在 ECS 的 SSH 终端运行下列命令查看变化，宿主机无需单独安装 `psql`：

```bash
cd /root/face-checkin
sudo docker compose exec -T db psql -U checkin -d checkin -c 'SELECT student_no,name,department,active,created_at FROM people ORDER BY created_at DESC LIMIT 10;'
sudo docker compose exec -T db psql -U checkin -d checkin -c 'SELECT p.student_no,p.name,a.day,a.checked_at FROM attendance a JOIN people p ON p.id=a.person_id ORDER BY a.checked_at DESC LIMIT 10;'
sudo docker compose exec -T db psql -U checkin -d checkin -c 'SELECT id,status,person_id,similarity,created_at FROM attempts ORDER BY id DESC LIMIT 10;'
```

建议在注册和签到操作前后分别截图同一查询输出；Windows 可用 `Win + Shift + S` 截图。提交前遮挡真实姓名和学号。

## I. 已完成的验证

此前在本地 Python 测试环境中，已校验两份模型的 SHA-256，并用 OpenCV 加载 YuNet 和 SFace。接口测试覆盖注册、重复学号、首次签到、同日重复签到、不同人脸未识别、空白照片拒绝、管理员登录/注销、照片库、照片更新、人员停用、统计与记录查询。当前仓库发布前还会检查源码语法、Compose 配置和提交清单。云服务器公网访问与实际吞吐需要在目标 ECS 上验证。
