(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsLogs = {
    async loadLogFiles() {
      this.logsLoading = true;

      try {
        const data = await this.auth_fetch("/api/logs");
        this.logFiles = data.logs || [];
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
        this.logFiles = [];
      } finally {
        this.logsLoading = false;
      }
    },
    async loadLogContent(filename) {
      this.selectedLogFile = filename;
      this.logContentLoading = true;
      this.logContentError = "";

      try {
        const data = await this.auth_fetch("/api/logs/" + filename);
        if (data.error) {
          this.logContentError = data.error;
          this.logContent = "";
        } else {
          this.logContent = data.content;
          this.logContentError = "";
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
        this.logContentError = "加载失败";
        this.logContent = "";
      } finally {
        this.logContentLoading = false;
      }
    },
  };
})();
