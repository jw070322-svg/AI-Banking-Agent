## DeepSleep · User Guide

The [1120 development version](AI_Banking_Agent_1120.ver1/README.md) combines the latest banking frontend with the CN stock research replay.
## Using the Lightweight ZIP Package
### Preparing the Local Model for the First Time
1. On Windows x64, install Python 3.11+ and Node.js 18+, then fully extract the review ZIP into a writable directory.
2. **Keep the computer connected to the internet the first time**, then double-click `01_启动演示.bat` in the extracted directory. The launcher will download the original Qwen2.5-0.5B-Instruct Q4_K_M model (about 491 MB), display the download progress, and verify the file size and SHA-256. It will then automatically load the bundled financial LoRA.
3. After the window shows “Local model is ready，” open <http://127.0.0.1:8808/>. Please keep the launcher window open. In the future, double-click the launcher in the same extracted directory; once verification passes, you can run inference offline. Online features such as real-time market data and official website verification still require an internet connection.
**If you choose to prepare the model manually, or if the review machine cannot connect to the internet**, download the original GGUF file on a computer with internet access, then copy it to `最新版本/model-assets/qwen2.5-0.5b-instruct-q4_k_m.gguf` inside the extracted directory. Keep the filename unchanged, then double-click the same launcher; it will automatically verify and use the local copy. If the download is interrupted, you can rerun the launcher. [Official model download](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf) · [Project backup download](https://media.githubusercontent.com/media/jw070322-svg/AI-Banking-Agent/b283030b8d52c2825be338773f3596a9543550a5/AI_Banking_Agent_1102.ver1/%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC/model-assets/qwen2.5-0.5b-instruct-q4_k_m.gguf)
The file size is **491,400,032 bytes**, and the SHA-256 is `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.
## ZIP Package with Built-in Local Model 
[ZIP package with the full-featured local model](releases/AI_Banking_Agent_1102.ver3.zip)

### This project is constructed by Eva Wang, Valerie Xie, Ethan Yuan, Yuki Yang and Jackson Wang.
### Copyright © 2026 DeepSleep. All rights reserved.

All proprietary source code, software architecture, algorithm implementations, user interface designs, and original content associated with this product are the intellectual property of DeepSleep, except where otherwise indicated. Unauthorized reproduction, modification, distribution, or commercial use is prohibited, except as permitted by applicable law or license.
