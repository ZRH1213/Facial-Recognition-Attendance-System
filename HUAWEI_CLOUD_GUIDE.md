# 华为云从零部署教程：FacePass 人脸签到系统

适用对象：第一次使用华为云、使用 Windows 电脑、希望让助教通过**公网 IP**在手机上访问本项目的同学。按本教程操作，需要你自己完成账号实名认证、购买资源和输入密码；代码和两个人脸模型已在交付压缩包中。

> **先决定区域。**本教程默认选华为云 **“中国-香港”** 区域。华为云说明：中国大陆节点的网站，即使只通过 IP 访问也需要备案；中国香港等非大陆节点不需要备案。若你已经购买大陆 ECS，请先看本文第 11 节。区域在购买后不能直接切换。[华为云备案说明](https://support.huaweicloud.com/icp_faq/icp_05_0145.html) · [ECS 购买说明](https://support.huaweicloud.com/usermanual-ecs/ecs_03_7002.html)

## 0. 先看清要申请什么

| 资源/功能 | 本项目怎么选 | 用途 |
|---|---|---|
| 华为云账号 | 个人账号 + 实名认证 | 购买和管理云资源 |
| 学生认证 | 符合条件可选做 | 查看当时可用的学生优惠，不影响部署 |
| ECS 弹性云服务器 | 1 台，Ubuntu 22.04/24.04，x86_64，建议 2 vCPU/4 GiB | 运行网页、API、人脸模型和数据库 |
| 系统盘 | 建议 40 GiB 或更大 | 保存系统、Docker 镜像和数据卷 |
| VPC + 子网 | 使用购买页自动创建的默认 VPC/子网即可 | ECS 的私有网络 |
| 安全组 | 允许 TCP 22 和 8000 入站 | SSH 上传代码、手机访问网站 |
| EIP 弹性公网 IP | 购买 ECS 时选“现在购买”，与 ECS 同区域 | 获得公网地址 |
| RDS/OBS/域名/ELB | 本次不需要申请 | 数据库和标准照片由本项目的 Docker 卷保存；按 IP 演示不需要域名 |

**估算配置**是课程演示的起点，不保证高峰吞吐。正式购买前看订单价格，不在教程中假定某个固定费用。ECS 和 EIP 都可能分别计费。[华为云 ECS 购买流程](https://support.huaweicloud.com/usermanual-ecs/ecs_03_7002.html)

## 1. 注册华为云账号、实名认证

1. 在电脑浏览器打开 [华为云官网](https://www.huaweicloud.com/)，右上角点 **“注册”**，按页面提示创建个人账号。登录后进入**管理控制台**。[官方注册步骤](https://support.huaweicloud.com/intl/zh-cn/usermanual-account/account_id_001.html)
2. 点右上角账号名 → **账号中心** → 左侧 **实名认证** → **个人认证**，按页面提示完成。未实名认证会影响购买 ECS。[官方实名认证入口](https://support.huaweicloud.com/usermanual-account/account_auth_00001.html)
3. 如果你符合条件，可在个人实名认证之后做**学生认证**：账号中心里寻找“学生认证”，填写与实名认证一致的信息，并按页面要求上传材料。学生认证只影响可能获得的优惠；不完成也可按普通方式购买。[官方学生认证说明](https://support.huaweicloud.com/usermanual-account/zh-cn_topic_0069253575.html)
4. 如购买页提示余额不足，到控制台的**费用与成本/资金管理**按提示充值。具体余额、优惠和计费以你账号显示为准。

不要把华为云账号密码、短信验证码、身份证照片发给任何队友或写进项目文件。

## 2. 购买 ECS 服务器和 EIP

1. 在华为云控制台顶部搜索 **“弹性云服务器 ECS”**，进入 ECS 列表，点击 **“购买弹性云服务器”** → **“自定义购买”**。以下字段按当前购买页依次设置；页面排版可能调整，以字段名称为准。[官方自定义购买指南](https://support.huaweicloud.com/usermanual-ecs/ecs_03_7002.html)
2. **计费模式**选“按需计费”，适合三周课程演示后释放。不要选可能被中断的竞价实例。**区域**选“中国-香港”；**可用区**可选随机分配。如果账号里看不到香港区域，先核对站点和账号可用区域，再选择其他可用的非大陆区域。购买前再次确认区域，因为购买后不能直接切换。
3. **实例规格**选 x86 计算架构、建议 **2 vCPU / 4 GiB 内存**。如果该规格售罄，选同区域同架构的相近规格。**镜像**选公共镜像 **Ubuntu 22.04 LTS 或 24.04 LTS 64 位**。不要选 Windows 镜像或 ARM/鲲鹏规格；本教程的 Docker 命令按 x86 Ubuntu 编写。
4. **系统盘**选 40 GiB 或更大；本项目不必额外买数据盘。**VPC/子网**用购买页的默认项即可。**安全组**可先选新建的 `facepass-sg`，或使用购买页提供的默认安全组，购买后按第 3 节核对规则。不要选给所有端口开放公网的安全组模板。
5. **弹性公网 IP**必须选择 **“现在购买”**，不要选“暂不购买”。选择购买页可用的公网带宽方案，例如按流量计费、带宽上限 5 Mbit/s；这是示例，不是固定要求。若页面有 **“随实例释放”**，演示结束准备删除 ECS 的话可勾选。EIP 是独立资源，费用以订单确认页为准。[官方 EIP 购买字段](https://support.huaweicloud.com/usermanual-ecs/ecs_03_7002.html)
6. **云服务器名称**填 `facepass-ecs`。**登录凭证**推荐先选“密码”，设置一个与项目管理员密码不同的强密码，并妥善保存；华为云公共 Linux 镜像一般用 `root` 用户登录。也可选密钥对，务必在创建时下载/保留私钥，后续 SSH 和 SCP 都要加 `-i 私钥文件`。[官方登录说明](https://support.huaweicloud.com/usermanual-ecs/zh-cn_topic_0017955633.html)
7. 到**确认配置**页逐项复核：区域、Ubuntu 镜像、CPU/内存、系统盘、EIP、带宽和订单价格。确认后购买。等待 ECS 状态变成 **“运行中”**，在 ECS 列表或详情页抄下**弹性公网 IP**，后面记作 `EIP`。

### 如果买 ECS 时漏选 EIP

在控制台搜索 **“弹性公网 IP EIP”** → **“购买弹性公网 IP”**，选择与 ECS **同一个区域**，按需计费并完成购买；然后回 ECS 列表，在目标实例的 **“更多 > 网络/安全组 > 绑定弹性公网 IP”** 中选择刚买的 EIP。没有 EIP 的 ECS 不能按本教程通过公网 SSH 或用手机访问。[申请 EIP](https://support.huaweicloud.com/usermanual-eip/eip_0008.html) · [绑定 EIP](https://support.huaweicloud.com/usermanual-ecs/zh-cn_topic_0174917535.html)

## 3. 申请并配置安全组端口

在 ECS 列表点 `facepass-ecs` → 找到“安全组” → 点击关联的安全组名称 → 进入 **“入方向规则”** → **“添加规则”**。若创建了新安全组，先确认它已关联这台 ECS。逐条添加：

| 策略 | 类型 | 协议端口 | 源地址 | 说明 |
|---|---|---|---|---|
| 允许 | IPv4 | TCP 22 | 你电脑当前公网 IPv4 `/32` | 只让自己的电脑 SSH 登录；网络换了需更新这个地址 |
| 允许 | IPv4 | TCP 8000 | `0.0.0.0/0` | 让手机和助教访问签到网页 |

如果暂时不知道自己电脑的公网 IPv4，可先在浏览器搜索“本机公网 IP”，将查到的地址填成 `x.x.x.x/32`。不要把私网地址 `192.168.x.x` 当作公网来源。不要开放数据库端口 **5432**。安全组控制台的字段可能显示为“协议端口/端口范围”“源地址”，含义相同。[官方添加安全组规则](https://support.huaweicloud.com/intl/zh-cn/usermanual-vpc/zh-cn_topic_0030969470.html)

如果系统里启用了 UFW，还要在登录服务器后运行 `sudo ufw status` 检查；需要时执行 `sudo ufw allow 8000/tcp`。**公网放行以华为云安全组为首要检查点。**

## 4. 从 Windows 登录华为云 ECS

1. Windows 打开 PowerShell，运行 `Get-Command ssh,scp`。若找不到命令，在 Windows 设置的“可选功能”中安装 **OpenSSH 客户端**。
2. 把下面的 `EIP` 换成 ECS 详情页显示的真实弹性公网 IP：

   ```powershell
   $EIP = "填入你的弹性公网IP"
   ssh "root@$EIP"
   ```

3. 第一次连接会提示保存服务器指纹，确认连接的是自己的 ECS 后输入 `yes`。然后输入购买 ECS 时设置的**服务器登录密码**；终端不显示星号是正常的。成功后会出现 `root@...` 命令提示符。[华为云 Linux ECS 登录说明](https://support.huaweicloud.com/usermanual-ecs/zh-cn_topic_0017955633.html)
4. 如果购买时选了密钥对，改用：

   ```powershell
   ssh -i "C:\你的私钥目录\你的密钥.pem" "root@$EIP"
   ```

5. 登录后检查系统：

   ```bash
   cat /etc/os-release
   uname -m
   df -h /
   ```

应看到 Ubuntu、`x86_64`，系统盘有可用空间。如果 SSH 超时，先检查 ECS 是否运行、是否有 EIP、EIP 是否同区域、22 端口安全组是否放行当前电脑公网 IP。

## 5. 在 Ubuntu 安装 Docker 和 Compose

以下命令在**服务器 SSH 终端**执行。请整块复制；这是按 [Docker 官方 Ubuntu 安装文档](https://docs.docker.com/engine/install/ubuntu/)整理的 apt 仓库方式。

```bash
sudo apt update
sudo apt install -y ca-certificates curl unzip
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker --version
sudo docker compose version
```

如果镜像本身已装 Docker，先运行 `sudo docker compose version`；能输出版本即可跳过安装。若 `apt update` 无法连接 Docker 官方站点，先检查 EIP、出方向网络与 DNS，不要继续执行后面的部署命令。

## 6. 从 GitHub 获取项目并准备模型

在**已登录的服务器终端**执行：

```bash
cd /root
sudo apt install -y git python3
git clone https://github.com/ZRH1213/Facial-Recognition-Attendance-System.git face-checkin
cd /root/face-checkin
python3 download_models.py
ls -lh models/*.onnx
```

源码仓库不包含 ONNX 模型。下载脚本从 OpenCV Zoo 获取 YuNet、SFace，并验证固定 SHA-256。下载完成会显示 `Verified`，再次运行会显示两次 `OK`。

如果 ECS 下载模型很慢或失败，在**自己的 Windows PowerShell** 中先将本仓库克隆到本机，安装 Python 3.11 后下载，再上传模型：

```powershell
git clone https://github.com/ZRH1213/Facial-Recognition-Attendance-System.git
cd Facial-Recognition-Attendance-System
py -3.11 download_models.py
$EIP = "填入你的弹性公网IP"
scp .\models\face_detection_yunet_2023mar.onnx "root@${EIP}:/root/face-checkin/models/"
scp .\models\face_recognition_sface_2021dec.onnx "root@${EIP}:/root/face-checkin/models/"
```

密钥登录时在 `scp` 后添加 `-i "C:\你的私钥目录\你的密钥.pem"`。传完后回服务器重新运行 `python3 download_models.py`，确认两次 `OK` 后继续。

## 7. 配置数据库和管理员密码

以下命令继续在服务器的 `/root/face-checkin` 目录执行：

```bash
cp .env.example .env
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
nano .env
```

记下随机字符串，在 `nano` 里至少修改这些行：

```dotenv
DB_PASSWORD=你自己设置的英文字母数字密码
ADMIN_USERNAME=admin
ADMIN_PASSWORD=你自己设置的另一组强密码
SESSION_SECRET=刚才生成的完整随机字符串
COOKIE_SECURE=false
ALLOW_PUBLIC_REGISTRATION=true
FACE_DETECTION_SCORE_THRESHOLD=0.60
MATCH_THRESHOLD=0.40
```

- `DB_PASSWORD` **只用英文字母和数字**，因为 Compose 把它放进 PostgreSQL 连接 URL；不要与 `ADMIN_PASSWORD` 相同。
- `SESSION_SECRET` 至少 32 字符，不要保留模板值。`ADMIN_PASSWORD` 至少 8 字符。ECS 的 root 登录密码、数据库密码、网页管理员密码是三套不同凭证。
- `.env.example` 中的 `DATABASE_URL=sqlite:///...` 在 Docker Compose 里会被自动覆盖成 PostgreSQL URL，不必修改。
- `FACE_DETECTION_SCORE_THRESHOLD` 控制 YuNet 是否检测到人脸；`MATCH_THRESHOLD` 控制检测到的人脸是否匹配已录入人员。演示默认分别为 `0.60` 和 `0.40`；降低匹配阈值会增加误识风险。
- 在 `nano` 按 `Ctrl+O`、回车保存，再按 `Ctrl+X` 退出。

随后运行：

```bash
chmod 600 .env
sudo docker compose config --quiet
```

第二条无输出即为 Compose 配置可解析。若提示 `DB_PASSWORD is missing`，说明 `.env` 没存好或当前目录不对。

## 8. 启动服务器并检查公网访问

在 `/root/face-checkin` 目录执行：

```bash
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs --tail=80 web
curl -fsS http://127.0.0.1:8000/api/health
```

首次构建需要下载 Python、PostgreSQL 镜像并安装依赖，时间取决于 ECS 网络。`ps` 中 `db`、`web` 应为运行状态；最后一条应返回含 `"ok":true` 的 JSON。

再回**Windows PowerShell**测试公网地址：

```powershell
$EIP = "填入你的弹性公网IP"
Invoke-RestMethod "http://${EIP}:8000/api/health"
```

若返回 `ok: True`，手机关闭 Wi-Fi，用移动网络打开 `http://EIP:8000`。网页应显示“拍照签到 / 人员注册 / 管理后台”。这也证明助教可通过公网 IP 访问。手机浏览器的“拍照或选择照片”菜单依设备而异；项目使用文件上传的 `capture` 属性。[MDN 移动设备拍照说明](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Attributes/capture)

## 9. 演示三个功能并截图

准备愿意参与演示的 A、B 两位测试人员。A 的注册照和签到照最好现场分别拍摄；B 不录入。

1. **注册并录入信息**：手机“人员注册”填 A 的姓名、学号、院系，上传单人清晰正面照；页面出现“注册成功”。管理员点“管理后台”，用 `.env` 中的账号密码登录，在照片库确认 A 的标准照。
2. **已录入人员签到**：切换“拍照签到”，A 重新拍照上传，看到“签到成功”；再上传一次应显示“今天已经签到”。
3. **未录入人员签到**：B 拍照上传，看到“未识别到已录入人员”；管理员“最近签到记录”出现“未识别”。

建议截图：华为云 ECS 列表中的运行状态与 EIP、安全组 22/8000 规则、手机注册页和成功反馈、手机签到成功/重复/未识别、管理员照片库和记录页。不要在截图中暴露 ECS 密码、`.env` 或敏感个人信息。完整三次提交清单见 [README.md 的 D 节](README.md)。

服务器数据库变化截图，在 SSH 终端执行：

```bash
cd /root/face-checkin
sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT student_no,name,department,active,created_at FROM people ORDER BY created_at DESC LIMIT 10;'
sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT p.student_no,p.name,a.day,a.checked_at FROM attendance a JOIN people p ON p.id=a.person_id ORDER BY a.checked_at DESC LIMIT 10;'
sudo docker compose exec db psql -U checkin -d checkin -c 'SELECT id,status,person_id,similarity,created_at FROM attempts ORDER BY id DESC LIMIT 10;'
```

## 10. 排错与后续维护

| 现象 | 按顺序检查 |
|---|---|
| `ssh` 超时 | ECS“运行中” → 已绑定 EIP → 安全组 TCP 22 的来源是否为当前电脑公网 IP → 本地网络是否拦 22。 |
| 服务器 `curl 127.0.0.1:8000` 失败 | `sudo docker compose ps` → `sudo docker compose logs --tail=100 web` → `.env` 是否完整 → `ls -lh models/*.onnx`。 |
| 服务器本地健康，但手机访问超时 | EIP 是否绑定这台 ECS → 安全组 TCP 8000 来源 `0.0.0.0/0` → 手机是否用正确的 `http://EIP:8000` → UFW 是否启用。 |
| Docker 下载失败 | 检查 EIP、出方向规则、DNS 和 ECS 是否能访问 Docker 官方仓库；Docker 安装/拉镜像需要公网。 |
| 管理员密码改 `.env` 后仍不生效 | 管理员账号在首次启动时写入数据库；改环境变量不会重置旧账号。保留首次密码，或参考项目 README 的重置说明。 |
| 识别人脸失败 | 保证单人正面照、脸足够大、无强逆光；管理后台可更换标准照。 |

常用维护命令：

```bash
cd /root/face-checkin
sudo docker compose logs -f web       # 实时日志；Ctrl+C 退出查看
sudo docker compose restart web       # 重启网页服务
sudo docker compose down              # 停容器；默认保留数据库/照片卷
sudo docker compose up -d --build     # 更新项目后重建
```

演示结束可将 `.env` 的 `ALLOW_PUBLIC_REGISTRATION` 改为 `false`，再执行 `sudo docker compose up -d`。**HTTP 公网访问会明文传输管理员密码和照片**，请只用自愿参与的测试数据；若要长期使用，应另配域名与 HTTPS，再把 `COOKIE_SECURE` 设为 `true`。

### 结束使用时的计费处理

`docker compose down` 只是停止容器，并不会删除或停止 ECS/EIP 计费。先保存作业截图和需要保留的数据，再在华为云控制台分别核对 ECS、EIP、云硬盘等资源的状态。按需 ECS 即使关机，云硬盘与 EIP 等仍可能计费；不再使用时按控制台流程**删除 ECS 并释放 EIP**，随后在费用账单中确认。[华为云 ECS 停止计费说明](https://support.huaweicloud.com/intl/zh-cn/ecs_faq/zh-cn_topic_0046592591.html) · [EIP 释放与费用说明](https://support.huaweicloud.com/eip_faq/faq_eip_0034.html)

## 11. 已买中国大陆 ECS 的分支

如果你已有中国大陆区域 ECS，**不要假设只用 IP、不买域名就能免备案**。华为云说明大陆节点的 IP 访问网站也属于需备案场景；在备案完成前，不应按本教程直接对公众开放网站。去华为云控制台的 **“备案/ICP备案”** 入口，根据你的主体和 IP 访问场景提交申请，按页面要求准备符合备案条件的云资源与材料，取得备案结果后再开放公网访问。华为云备案资格对服务器购买方式和周期有要求，具体以官方页面和账号实际可选项为准。[IP 访问备案问答](https://support.huaweicloud.com/icp_faq/icp_05_0145.html) · [备案场景](https://support.huaweicloud.com/icprb-icp/icp_01_0010.html) · [备案流程](https://support.huaweicloud.com/usermanual-icp/zh-cn_topic_0000002127712329.html)

如果仍未买服务器，而作业要尽快通过公网 IP 演示，回到第 2 节选中国-香港区域更直接；仍需完成账号实名认证并支付 ECS/EIP 费用。
