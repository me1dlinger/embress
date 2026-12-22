(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsWhitelist = {
    async showWhitelist() {
      try {
        const data = await this.auth_fetch("/api/whitelist");
        this.whitelistFiles = data.whitelist || [];
        this.showWhitelistModal = true;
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
        this.whitelistFiles = [];
      }
    },
    async getWhitelist() {
      try {
        const data = await this.auth_fetch("/api/whitelist");
        this.whitelistFiles = data.whitelist || [];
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
        this.whitelistFiles = [];
      }
    },
    async addToWhitelist(filePath) {
      this.addToWhitelistLoading = true;

      try {
        // 预留接口调用
        const result = await this.auth_fetch("/api/whitelist", {
          method: "POST",
          body: JSON.stringify({
            file_path: filePath,
          }),
        });
        if (result.success) {
          // 添加成功，从列表中移除该文件
          this.unrenamedFiles = this.unrenamedFiles.filter(
            (file) => file.path !== filePath
          );

          // 如果列表为空，关闭弹窗
          if (this.unrenamedFiles.length === 0) {
            this.closeUnrenamedModal();
          }

          // 刷新数据
          this.loadSystemStatus();
          this.loadHistory();
        } else {
          this.showModalComponent(
            "error",
            "白名单添加失败",
            result.message || "未知错误",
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
        this.addToWhitelistLoading = false;
      }
    },
    async deleteFromWhitelist(filePath) {
      this.deleteFromWhitelistLoading = true;

      try {
        const result = await this.auth_fetch("/api/whitelist", {
          method: "DELETE",
          body: JSON.stringify({
            file_path: filePath,
          }),
        });
        if (result.success) {
          this.whitelistFiles = this.whitelistFiles.filter(
            (file) => file.path !== filePath
          );

          // 如果列表为空，关闭弹窗
          if (this.whitelistFiles.length === 0) {
            this.closeWhitelistModal();
          }
          // 刷新数据
          this.loadSystemStatus();
          this.loadHistory();
        } else {
          this.showModalComponent(
            "error",
            "移出白名单失败",
            result.message || "未知错误",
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
        this.deleteFromWhitelistLoading = false;
      }
    },
    async addNewWhitelist() {
      const path = this.newWhitelistPath.trim();
      if (!path || this.whitelistCheckLoading) return;

      this.whitelistCheckLoading = true;
      try {
        const stat = await this.auth_fetch(
          "/api/fs/stat?path=" + encodeURIComponent(path)
        );
        if (!stat.success || !stat.exists) {
          this.showModalComponent(
            "warning",
            "警告",
            stat.message || "路径不存在于媒体库中",
            "bi-exclamation-circle"
          );
          return;
        }
        // 目录以相对媒体根路径存储，文件以媒体库内绝对路径存储（与白名单匹配逻辑一致）
        const storedPath = stat.storage_path;
        if (stat.type === "directory" && storedPath === "") {
          this.showModalComponent(
            "warning",
            "警告",
            "不能将媒体库根目录加入白名单",
            "bi-exclamation-circle"
          );
          return;
        }

        // 检查是否已存在
        const exists =
          this.whitelistFiles.some((file) => file.path === storedPath) ||
          this.newWhitelistItems.some((item) => item.path === storedPath);
        if (exists) {
          this.showModalComponent(
            "warning",
            "警告",
            "该路径已在白名单中",
            "bi-x-circle"
          );
          return;
        }

        // 解析路径信息用于展示
        const pathInfo = this.parsePath(storedPath);
        this.newWhitelistItems.push({
          path: storedPath,
          type: stat.type === "directory" ? "directory" : "file",
          file_name: pathInfo.file_name,
          file_directory: pathInfo.file_directory,
        });
        this.newWhitelistPath = "";
      } catch (error) {
        this.showModalComponent(
          "error",
          "路径校验失败",
          "路径校验失败：网络错误",
          "bi-x-circle"
        );
      } finally {
        this.whitelistCheckLoading = false;
      }
    },
    removeNewWhitelistItem(index) {
      this.newWhitelistItems.splice(index, 1);
    },
    getNewWhitelistItems() {
      return this.newWhitelistItems.map((item) => ({
        path: item.path,
        type: item.type,
        file_name: item.file_name,
        file_directory: item.file_directory,
        timestamp: new Date().toISOString(),
      }));
    },
    async submitNewWhitelistItems() {
      if (this.newWhitelistItems.length === 0) return;
      this.addToWhitelistLoading = true;
      try {
        const result = await this.auth_fetch("/api/whitelist", {
          method: "POST",
          body: JSON.stringify({ items: this.getNewWhitelistItems() }),
        });
        if (result.success) {
          this.newWhitelistItems = [];
          this.loadSystemStatus();
          this.loadHistory();
        } else {
          this.showModalComponent(
            "error",
            "批量添加失败",
            result.message || "未知错误",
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
        this.addToWhitelistLoading = false;
        this.getWhitelist();
      }
    },
    closeWhitelistModal() {
      this.showWhitelistModal = false;
      this.newWhitelistItems = [];
      this.newWhitelistPath = "";
    },
  };
})();
