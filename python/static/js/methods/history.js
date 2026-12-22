(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsHistory = {
    async loadHistory() {
      this.historyLoading = true;
      const filterHistoryFlag = this.showFilteredOnly ? 1 : 0;
      try {
        const data = await this.auth_fetch("/api/history/" + filterHistoryFlag);

        this.history = data.history || [];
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
        this.history = [];
      } finally {
        this.historyLoading = false;
      }
    },
    setGroupBy(groupBy) {
      this.groupBy = groupBy;
      // 切换分组方式时重置筛选
      this.selectedTypeFilter = "all";
    },
    compareSeasonNames(a, b) {
      if (a === "未知季度" && b !== "未知季度") return 1;
      if (b === "未知季度" && a !== "未知季度") return -1;
      if (a === "未知季度" && b === "未知季度") return 0;

      const extractNumber = (str) => {
        const match = str.match(/第?(\d+)[季部]/);
        if (match) {
          return parseInt(match[1]);
        }
        const seasonMatch = str.match(/[Ss]eason\s*(\d+)|[Ss](\d+)/);
        if (seasonMatch) {
          return parseInt(seasonMatch[1] || seasonMatch[2]);
        }
        return str;
      };

      const numA = extractNumber(a);
      const numB = extractNumber(b);
      if (typeof numA === "number" && typeof numB === "number") {
        return numA - numB;
      }
      if (typeof numA === "number" && typeof numB === "string") {
        return -1;
      }
      if (typeof numA === "string" && typeof numB === "number") {
        return 1;
      }
      return a.localeCompare(b);
    },
    getSeasonIcon(seasonName) {
      if (seasonName.includes("第") && seasonName.includes("季")) {
        return "bi-collection text-primary";
      }
      return "bi-folder text-info";
    },
    async toggleFilter() {
      this.showFilteredOnly = !this.showFilteredOnly;
      await this.loadHistory();
    },
  };
})();
