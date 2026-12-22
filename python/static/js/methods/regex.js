(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsRegex = {
    async showRegexConfig() {
      this.showRegexModal = true;
      this.regexError = "";
      await this.loadRegexPatterns();
    },
    closeRegexModal() {
      this.showRegexModal = false;
      this.regexError = "";
    },
    openRegexDebugModal() {
      this.showRegexDebugModal = true;
      this.debugFileName = "";
      this.debugResults = [];
    },
    closeRegexDebugModal() {
      this.showRegexDebugModal = false;
    },
    createRegex(pattern) {
      try {
        return new RegExp(pattern, "i");
      } catch (e) {
        // 如果正则表达式无效，尝试转义特殊字符
        try {
          const escaped = pattern.replace(/[-\/\\^$*+?.()|[\]{}]/g, "\\$&");
          return new RegExp(escaped, "i");
        } catch (e) {
          console.error("无法创建正则表达式:", pattern);
          return null;
        }
      }
    },
    runDebug() {
      if (!this.debugFileName) return;

      this.debugLoading = true;
      this.debugResults = [];

      try {
        // 测试所有正则表达式
        const allPatterns = [
          ...this.regexPatterns.episode_only.map((p) => ({
            type: "episode_only",
            pattern: p,
          })),
          ...this.regexPatterns.season_episode.map((p) => ({
            type: "season_episode",
            pattern: p,
          })),
        ];

        // 先收集所有结果
        let results = [];
        for (const item of allPatterns) {
          const regex = this.createRegex(item.pattern);
          const result = regex ? this.debugFileName.match(regex) : null;

          results.push({
            type: item.type,
            pattern: item.pattern,
            matched: result !== null,
            fullMatch: result ? result[0] : null,
            groups: result ? result.slice(1) : [],
            error: !regex ? "无效的正则表达式" : null,
            // 添加排序权重
            sortWeight: result ? result[0].length * 10 + result.length : 0,
          });
        }

        // 对结果进行排序 - 匹配成功的优先，然后按匹配长度和捕获组数量排序
        this.debugResults = results.sort((a, b) => {
          if (a.matched !== b.matched) {
            return b.matched - a.matched; // 匹配的排在前面
          }
          if (a.matched && b.matched) {
            return b.sortWeight - a.sortWeight; // 匹配长度更长的优先
          }
          return 0;
        });
      } catch (error) {
        console.error("调试出错:", error);
        this.showError("调试过程中出错", "调试错误");
      } finally {
        this.debugLoading = false;

        // 自动滚动到顶部
        this.$nextTick(() => {
          const container = document.querySelector(".debug-results");
          if (container) {
            container.scrollTop = 0;
          }
        });
      }
    },
    async loadRegexPatterns() {
      this.regexLoading = true;

      try {
        const data = await this.auth_fetch("/api/regex-patterns");
        if (data.success) {
          // 确保格式化为数组
          if (typeof data.patterns === "string") {
            this.regexPatterns = JSON.parse(data.patterns);
          } else {
            this.regexPatterns = data.patterns;
          }
        } else {
          this.regexError = "加载失败: " + data.message;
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
        this.regexError = "加载失败: 网络错误";
      } finally {
        this.regexLoading = false;
      }
    },
    addRegexItem(type) {
      this.regexPatterns[type].push("");
    },
    removeRegexItem(type, index) {
      this.regexPatterns[type].splice(index, 1);
    },
    async saveRegexPatterns() {
      this.regexSaving = true;
      this.regexError = "";

      try {
        const result = await this.auth_fetch("/api/regex-patterns", {
          method: "POST",
          body: JSON.stringify(this.regexPatterns),
        });
        if (result.success) {
          this.closeRegexModal();
          this.showSuccess("正则配置已保存", "保存成功");
        } else {
          this.regexError = "保存失败: " + result.message;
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
        this.regexError = "保存失败: 网络错误";
      } finally {
        this.regexSaving = false;
      }
    },
    triggerImportFile() {
      this.$refs.importFileInput.click();
    },
    async handleImportFile(event) {
      const file = event.target.files[0];
      if (!file) return;

      // 验证文件类型
      if (!file.name.toLowerCase().endsWith(".json")) {
        this.regexError = "只支持 JSON 格式的配置文件";
        return;
      }

      // 验证文件大小 (限制为 1MB)
      if (file.size > 1024 * 1024) {
        this.regexError = "文件大小不能超过 1MB";
        return;
      }

      this.regexLoading = true;
      this.regexError = "";

      try {
        // 读取文件内容
        const fileContent = await this.readFileAsText(file);
        let configData;

        try {
          configData = JSON.parse(fileContent);
        } catch (parseError) {
          this.regexError = "JSON 文件格式无效";
          return;
        }

        // 验证配置数据结构
        if (!this.validateConfigData(configData)) {
          this.regexError = "配置文件格式不正确，请检查文件内容";
          return;
        }
        const result = await this.auth_fetch("/api/regex-patterns", {
          method: "POST",
          body: JSON.stringify(configData),
        });
        if (result.success) {
          // 成功后刷新数据
          await this.loadRegexPatterns();
          this.showSuccess("配置导入成功", "导入成功");
        } else {
          this.regexError = "导入失败: " + result.message;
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
            "导入失败: 网络错误",
            "bi-x-circle"
          );
        }
        this.regexError = "导入失败: 网络错误";
      } finally {
        this.regexLoading = false;
        // 清空文件输入，以便可以重复选择同一文件
        event.target.value = "";
      }
    },
    readFileAsText(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = (e) => resolve(e.target.result);
        reader.onerror = (e) => reject(new Error("文件读取失败"));
        reader.readAsText(file, "UTF-8");
      });
    },
    validateConfigData(data) {
      if (!data || typeof data !== "object") {
        return false;
      }

      // 检查必要的字段
      if (!data.episode_only || !Array.isArray(data.episode_only)) {
        return false;
      }

      if (!data.season_episode || !Array.isArray(data.season_episode)) {
        return false;
      }

      // 检查数组中的元素是否都是字符串
      const isValidArray = (arr) =>
        arr.every((item) => typeof item === "string");

      return (
        isValidArray(data.episode_only) && isValidArray(data.season_episode)
      );
    },
  };
})();
