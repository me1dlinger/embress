(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsScan = {
    openScanIntervalModal() {
      this.scanInterval = this.systemStatus.scan_interval;
      this.showScanIntervalModal = true;
    },
    formatInterval(seconds) {
      if (!seconds) return "";
      if (seconds < 60) return `${seconds}秒`;
      if (seconds < 3600) return `${Math.floor(seconds / 60)}分钟`;
      if (seconds < 86400) return `${Math.floor(seconds / 3600)}小时`;
      return `${Math.floor(seconds / 86400)}天`;
    },
    async updateScanInterval() {
      if (
        !this.scanInterval ||
        this.scanInterval < 60 ||
        this.scanInterval > 86400
      ) {
        this.scanIntervalError = "请输入60-86400秒之间的值";
        return;
      }

      this.scanIntervalLoading = true;
      this.scanIntervalError = "";

      try {
        const result = await this.auth_fetch("/api/config/scan-interval", {
          method: "POST",
          body: JSON.stringify({ scan_interval: this.scanInterval }),
        });
        if (result.success) {
          this.showSuccess("扫描间隔已更新", "配置成功");
          this.loadSystemStatus();
          this.showScanIntervalModal = false;
        } else {
          this.showModalComponent(
            "error",
            "配置失败",
            data.message ? data.message : "未知错误",
            "bi-x-circle"
          );
        }
      } catch (error) {
        if (error.status === 401) {
          // 鉴权失败逻辑
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "请求失败",
            "请求失败: 网络错误",
            "bi-x-circle"
          );
        }
      } finally {
        this.scanIntervalLoading = false;
      }
    },
    async toogleSchedulerState() {
      try {
        const data = await this.auth_fetch("/api/scheduler/toggle", {
          method: "POST",
        });
        this.loadSystemStatus();
      } catch (error) {
        if (error.status === 401) {
          // 鉴权失败逻辑
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "请求失败",
            "请求失败: 网络错误",
            "bi-x-circle"
          );
        }
      }
    },
    async performManualScan() {
      this.scanLoading = true;

      try {
        const data = await this.auth_fetch("/api/manual-scan", {
          method: "POST",
        });

        if (data.success) {
          this.lastScanResult = data.result;
          // 刷新其他数据
          this.loadHistory();
          this.loadChangeRecords();
          this.loadSystemStatus();
          this.showSuccess("文件扫描已完成，结果已更新。", "扫描成功");
        } else {
          this.showModalComponent(
            "error",
            "扫描失败",
            data.message ? data.message : "未知错误",
            "bi-x-circle"
          );
        }
      } catch (error) {
        if (error.status === 401) {
          // 鉴权失败逻辑
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "请求失败",
            "请求失败: 网络错误",
            "bi-x-circle"
          );
        }
      } finally {
        this.scanLoading = false;
      }
    },
    closeSubPathModal() {
      this.showSubPathModal = false;
      this.subPath = ""; // 关闭时顺便清空
    },
    closeSubPathRollbackModal() {
      this.showSubPathRollbackModal = false;
      this.subPath = ""; // 关闭时顺便清空
    },
    async performSubScan() {
      if (!this.subPath.trim()) {
        this.showModalComponent(
          "warning",
          "警告",
          "请输入子路径",
          "bi-exclamation-triangle"
        );
        return;
      }

      this.subScanLoading = true;
      try {
        const data = await this.auth_fetch("/api/scan-directory", {
          method: "POST",
          body: JSON.stringify({ sub_path: this.subPath.trim() }),
        });
        if (data.success) {
          this.lastScanResult = data.result;
          // 刷新相关面板
          this.loadHistory();
          this.loadChangeRecords();
          this.loadSystemStatus();
          // 自动关闭
          this.closeSubPathModal();
          this.showSuccess("指定路径的扫描操作已完成。", "扫描成功");
        } else {
          this.showModalComponent(
            "error",
            "扫描失败",
            data.message ? data.message : "未知错误",
            "bi-x-circle"
          );
        }
      } catch (error) {
        if (error.status === 401) {
          // 鉴权失败逻辑
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "扫描失败",
            "网络错误",
            "bi-x-circle"
          );
        }
      } finally {
        this.subScanLoading = false;
      }
    },
    async performSubRollBack() {
      if (!this.subPath.trim()) {
        this.showModalComponent(
          "warning",
          "警告",
          "请输入Season路径",
          "bi-exclamation-triangle"
        );
        return;
      }
      this.subScanLoading = true;
      try {
        const data = await this.auth_fetch("/api/rollback", {
          method: "POST",
          body: JSON.stringify({ sub_path: this.subPath.trim() }),
        });
        if (data.success) {
          this.lastScanResult = data.result;
          // 刷新相关面板
          this.loadHistory();
          this.loadChangeRecords();
          this.loadSystemStatus();
          this.closeSubPathRollbackModal();
          this.showSuccess("指定路径的回滚操作已完成。", "回滚成功");
        } else {
          this.showModalComponent(
            "error",
            "回滚失败",
            data.message ? data.message : "未知错误",
            "bi-x-circle"
          );
        }
      } catch (error) {
        if (error.status === 401) {
          // 鉴权失败逻辑
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "请求失败",
            "请求失败: 网络错误",
            "bi-x-circle"
          );
        }
      } finally {
        this.subScanLoading = false;
      }
    },
    showUnrenamedFiles(files) {
      this.unrenamedFiles = files || [];
      this.showUnrenamedModal = true;
    },
    closeUnrenamedModal() {
      const editingFile = this.unrenamedFiles.find((file) => file.isRenaming);
      if (editingFile) {
        // 取消所有正在编辑的项目
        this.unrenamedFiles.forEach((file, index) => {
          if (file.isRenaming) {
            this.cancelRename(file, index);
          }
        });
      }
      this.showUnrenamedModal = false;
    },
    startRename(file, index) {
      // 取消其他正在编辑的项目
      this.unrenamedFiles.forEach((f, i) => {
        if (f.isRenaming && i !== index) {
          this.cancelRename(f, i);
        }
      });

      // 开始重命名 - 使用Vue.set或者重新赋值来触发响应式更新
      this.$set(file, "isRenaming", true);
      this.$set(file, "originalFileName", file.file_name);
      this.$set(file, "newFileName", file.file_name);
      this.$set(file, "renameError", "");
      this.$set(file, "isSubmitting", false);

      // 聚焦到输入框
      this.$nextTick(() => {
        const input = document.getElementById("rename-input-" + index);
        if (input) {
          input.focus();
          input.select();
        }
      });
    },
    cancelRename(file, index) {
      this.$set(file, "isRenaming", false);
      this.$set(file, "newFileName", "");
      this.$set(file, "renameError", "");
      this.$set(file, "isSubmitting", false);
      // 恢复原文件名
      if (file.originalFileName) {
        this.$set(file, "file_name", file.originalFileName);
      }
    },
    async confirmRename(file, index) {
      if (!file.newFileName || file.newFileName.trim() === "") {
        this.$set(file, "renameError", "文件名不能为空");
        return;
      }

      if (file.newFileName === file.originalFileName) {
        this.$set(file, "renameError", "新文件名与原文件名相同");
        return;
      }

      // 简单的文件名验证
      if (!/^[^<>:"/\\|?*]+$/.test(file.newFileName)) {
        this.$set(file, "renameError", "文件名包含非法字符");
        return;
      }

      this.$set(file, "renameError", "");
      this.$set(file, "isSubmitting", true);
      this.renameLoading = true;

      try {
        // 这里调用你的重命名API
        const result = await this.renameFile({
          file_path: file.file_directory,
          file_name: file.originalFileName,
          new_file_name: file.newFileName.trim(),
        });

        if (result.success) {
          // 重命名成功，更新文件信息
          this.$set(file, "file_name", file.newFileName.trim());
          this.$set(file, "isRenaming", false);
          this.$set(file, "newFileName", "");
          this.$set(file, "originalFileName", "");
          // 或者显示成功消息
          this.showSuccess("文件重命名成功", "文件重命名");
        } else {
          this.$set(file, "renameError", result.message || "重命名失败");
        }
      } catch (error) {
        this.$set(file, "renameError", "网络错误，请稍后重试");
        console.error("重命名失败:", error);
      } finally {
        this.$set(file, "isSubmitting", false);
        this.renameLoading = false;
      }
    },
    async renameFile(data) {
      return this.auth_fetch("/api/rename-file", {
        method: "POST",
        body: JSON.stringify(data),
      });
    },
    parsePath(path) {
      if (!path) return { file_name: "", file_directory: "" };

      // 处理路径分隔符（兼容Windows和Linux）
      const normalizedPath = path.replace(/\\/g, "/");
      const lastSlashIndex = normalizedPath.lastIndexOf("/");

      if (lastSlashIndex === -1) {
        // 只有文件名，没有目录路径
        return {
          file_name: path,
          file_directory: "",
        };
      }

      return {
        file_name: normalizedPath.substring(lastSlashIndex + 1),
        file_directory: normalizedPath.substring(0, lastSlashIndex),
      };
    },
  };
})();
