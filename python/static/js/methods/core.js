(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsCore = {
    refreshActive() {
      const loaders = {
        dashboard: () => this.loadSystemStatus(),
        history: () => this.loadHistory(),
        records: () => this.loadChangeRecords(),
        logs: () => this.loadLogFiles(),
      };
      (loaders[this.activeTab] || loaders.dashboard)();
    },
    showToast(
      message,
      type = "info",
      title = null,
      duration = 3000,
      callback = null
    ) {
      const id = ++this.toastId;
      const toast = {
        id,
        message,
        type,
        title,
        duration,
        callback,
        visible: false,
      };

      this.toasts.push(toast);

      setTimeout(() => {
        const toastIndex = this.toasts.findIndex((t) => t.id === id);
        if (toastIndex !== -1) {
          this.toasts[toastIndex].visible = true;
        }
      }, 50);

      setTimeout(() => {
        this.removeToast(id);
      }, duration);

      return id;
    },
    removeToast(id) {
      const toastIndex = this.toasts.findIndex((t) => t.id === id);
      if (toastIndex !== -1) {
        const toast = this.toasts[toastIndex];

        // 执行回调
        if (toast.callback && typeof toast.callback === "function") {
          toast.callback();
        }

        this.toasts[toastIndex].visible = false;
        setTimeout(() => {
          const index = this.toasts.findIndex((t) => t.id === id);
          if (index !== -1) {
            this.toasts.splice(index, 1);
          }
        }, 300);
      }
    },
    getToastIcon(type) {
      const icons = {
        success: "bi-check-circle-fill",
        error: "bi-x-circle-fill",
        warning: "bi-exclamation-triangle-fill",
        info: "bi-info-circle-fill",
      };
      return icons[type] || icons.info;
    },
    showSuccess(message, title = null, duration = 2000, callback = null) {
      return this.showToast(message, "success", title, duration, callback);
    },
    showError(message, title = null, duration = 5000, callback = null) {
      return this.showToast(message, "error", title, duration, callback);
    },
    showWarning(message, title = null, duration = 4000, callback = null) {
      return this.showToast(message, "warning", title, duration, callback);
    },
    showInfo(message, title = null, duration = 3000, callback = null) {
      return this.showToast(message, "info", title, duration, callback);
    },
    clearAllToasts() {
      this.toasts.forEach((toast) => {
        toast.visible = false;
      });

      setTimeout(() => {
        this.toasts = [];
      }, 300);
    },
    confirm(options = {}) {
      return new Promise((resolve) => {
        this.pendingConfirmResolve = resolve;
        this.showModalComponent(
          options.danger ? "warning" : "info",
          options.title || "确认操作",
          options.message || "",
          options.danger ? "bi-exclamation-triangle" : "bi-question-circle",
          true,
          () => this.settleConfirm(true)
        );
      });
    },
    settleConfirm(result) {
      const resolve = this.pendingConfirmResolve;
      this.pendingConfirmResolve = null;
      if (typeof resolve === "function") {
        resolve(result);
      }
    },
    async auth_fetch(url, options = {}) {
      const accessKey = localStorage.getItem("access_key");
      const defaultHeaders = {
        "Content-Type": "application/json",
        "X-Access-Key": accessKey || "",
      };
      const finalOptions = {
        method: "GET",
        ...options,
        headers: {
          ...defaultHeaders,
          ...(options.headers || {}),
        },
      };
      try {
        const response = await fetch(url, finalOptions);
        if (!response.ok) {
          const errorText = await response.text();
          const error = new Error(errorText || `HTTP ${response.status}`);
          error.status = response.status; // <== 关键
          throw error;
        }
        return await response.json();
      } catch (err) {
        throw err;
      }
    },
    async authenticate() {
      this.authLoading = true;
      this.authError = "";

      try {
        const result = await this.auth_fetch("/api/auth", {
          method: "POST",
          body: JSON.stringify({ access_key: this.accessKey }),
        });

        if (result.success) {
          this.isAuthenticated = true;
          localStorage.setItem("access_key", this.accessKey);
          this.loadInitialData();
        } else {
          this.authError = result.message;
          localStorage.removeItem("access_key");
        }
      } catch (error) {
        console.error("认证请求失败:", error);
        this.authError = "网络错误";
        localStorage.removeItem("access_key");
      } finally {
        this.authLoading = false;
      }
    },
    async autoAuthenticate() {
      const savedKey = localStorage.getItem("access_key");
      if (!savedKey) return;

      this.accessKey = savedKey;
      this.authLoading = true;
      this.isAuthenticated = true;
      try {
        const response = await fetch("/api/auth", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ access_key: savedKey }),
        });

        const result = await response.json();

        if (result.success) {
          this.isAuthenticated = true;
          this.loadInitialData();
        } else {
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "自动验证失败，请重新输入密钥";
        }
      } catch (error) {
        this.isAuthenticated = false;
        localStorage.removeItem("access_key");
        this.authError = "自动验证失败，请重试";
      } finally {
        this.authLoading = false;
      }
    },
    loadInitialData() {
      this.loadSystemStatus();
      this.loadHistory();
      this.loadChangeRecords();
      this.loadLogFiles();
    },
    async loadSystemStatus() {
      this.statusLoading = true;
      try {
        const data = await this.auth_fetch("/api/status");
        this.systemStatus = data;
        this.scanInterval = data.scan_interval;
        this.syncOrganizeState(data);
        if (data.last_scan) {
          this.lastScanResult = data.last_scan;
        }
        if (data.last_effect_scan) {
          this.lastEffectScanResult = data.last_effect_scan;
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
        this.systemStatus = null;
      } finally {
        this.statusLoading = false;
      }
    },
    showModalComponent(
      type,
      title,
      content,
      icon,
      hasCancel = false,
      callback = null
    ) {
      this.modalType = type;
      this.modalTitle = title;
      this.modalContent = content;
      this.modalIcon = icon;
      this.hasCancel = hasCancel;
      this.confirmCallback = callback;
      this.showModal = true;

      // 添加活动类以触发动画
      setTimeout(() => {
        const modalElement = document.querySelector(".custom-modal");
        if (modalElement) {
          modalElement.classList.add("active");
        }
      }, 10);
    },
    closeModal() {
      this.showModal = false;
      // 取消/关闭时让等待中的 confirm() 返回 false
      this.settleConfirm(false);
    },
    confirmAction() {
      if (this.confirmCallback && typeof this.confirmCallback === "function") {
        this.confirmCallback();
      }
      this.closeModal();
    },
    copyText(text) {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard
          .writeText(text)
          .then(() => {
            this.showSuccess("路径已复制到剪贴板", "复制成功");
          })
          .catch((err) => {
            console.error("Clipboard API 复制失败:", err);
            this.showError("复制失败，请重试", "操作失败");
            // 尝试 fallback
            this.fallbackCopyText(text);
          });
      } else {
        console.warn("Clipboard API 不可用，使用 fallback");
        this.fallbackCopyText(text);
      }
    },
    fallbackCopyText(text) {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "absolute";
      textarea.style.left = "-9999px";
      document.body.appendChild(textarea);
      textarea.select();
      try {
        const successful = document.execCommand("copy");
        if (successful) {
          this.showSuccess("路径已复制到剪贴板", "复制成功");
        } else {
          this.showError("复制失败，请手动选择文本", "操作失败");
        }
      } catch (err) {
        console.error("Fallback 复制异常:", err);
        this.showError("复制失败，请手动复制", "操作失败");
      }
      document.body.removeChild(textarea);
    },
    // ESC：依次关闭顶层弹窗 → 返回上一级页面 → 切回上一个 TAB
    handleEscape() {
      if (this.showModal) {
        this.closeModal();
        return;
      }
      if (this.pickerVisible) {
        this.closePicker();
        return;
      }
      if (this.showOrganizeResultModal) {
        this.closeOrganizeResult();
        return;
      }
      if (this.showScanDetailModal) {
        this.closeScanDetail();
        return;
      }
      const modalClosers = [
        [this.showProviderModal, () => this.closeProviderConfig()],
        [this.showAiModal, () => this.closeAiConfig()],
        [this.showWhitelistModal, () => this.closeWhitelistModal()],
        [this.showRegexDebugModal, () => this.closeRegexDebugModal()],
        [this.showRegexModal, () => this.closeRegexModal()],
        [this.showSubPathRollbackModal, () => this.closeSubPathRollbackModal()],
        [this.showSubPathModal, () => this.closeSubPathModal()],
        [this.showScanIntervalModal, () => (this.showScanIntervalModal = false)],
      ];
      for (let i = 0; i < modalClosers.length; i += 1) {
        if (modalClosers[i][0]) {
          modalClosers[i][1]();
          return;
        }
      }
      if (this.activeTab === "records" && this.selectedShow.media_type) {
        this.goBackToShows();
        return;
      }
      this.goBackTab();
    },
    formatDate(timestamp) {
      if (!timestamp) return "";
      const date = new Date(timestamp);
      return date.toLocaleString("zh-CN", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    },
  };
})();
