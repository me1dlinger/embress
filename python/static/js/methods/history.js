(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsHistory = {
    historyTargetLabel(record) {
      if (!record) return "";
      const raw = String(record.target || "").trim();
      if (record.scan_type === "organize" || raw === "AUTO") return "AUTO";
      // 空目标（新记录以 ROOT 标识媒体库根目录）与历史 SCAN 保持原样显示，不混入中文
      if (!raw) return "ROOT";
      return raw;
    },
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
    // 扫描/回滚/整理记录明细弹窗
    openScanDetail(record) {
      if (!record) return;
      if (record.scan_type === "organize") {
        this.showOrganizeResult(record);
        return;
      }
      this.scanDetailRecord = record;
      this.showScanDetailModal = true;
    },
    closeScanDetail() {
      this.showScanDetailModal = false;
      this.scanDetailRecord = null;
    },
    async rollbackScanDetail() {
      if (this.scanDetailRollbacking) return;
      const record = this.scanDetailRecord;
      if (!record || !Array.isArray(record.changes)) return;
      const rollbackItems = this.scanDetailRollbackItems;
      if (!rollbackItems.length) return;
      const fileCount = this.scanDetailRollbackFileCount;
      const dirCount = this.scanDetailDirCreateCount;
      const nfoCount = this.scanDetailNfoCount;
      const parts = [];
      if (fileCount) {
        parts.push(`将把本次扫描修改的 ${fileCount} 个文件恢复为原文件名/原位置`);
      }
      if (dirCount) {
        parts.push(`清理 ${dirCount} 个新建目录（仅空目录）`);
      }
      if (nfoCount) {
        parts.push(`${nfoCount} 个删除类操作无法恢复，将自动跳过`);
      }
      const confirmed = await this.confirm({
        title: "确认还原",
        message: `确认还原本次变更：${parts.join("；")}。确定继续吗？`,
        danger: true,
      });
      if (!confirmed) return;
      this.scanDetailRollbacking = true;
      try {
        const data = await this.auth_fetch("/api/rollback-changes", {
          method: "POST",
          body: JSON.stringify({
            changes: record.changes,
            target: record.target || "",
          }),
        });
        if (data.success) {
          const result = data.result || {};
          const failed = result.failed || 0;
          if (result.processed) {
            if (failed) {
              this.showWarning(
                `已回滚 ${result.processed} 项，${failed} 项失败`,
                "回滚完成"
              );
            } else {
              this.showSuccess(
                `已还原 ${result.processed} 项变更`,
                "回滚成功"
              );
            }
          } else if (failed) {
            this.showWarning(`${failed} 项回滚失败`, "回滚完成");
          } else {
            this.showInfo("没有可回滚的文件变更", "回滚提示");
          }
          this.closeScanDetail();
          await Promise.all([
            this.loadHistory(),
            this.loadSystemStatus(),
            this.loadChangeRecords(),
          ]);
        } else {
          this.showError(data.message || "回滚失败", "回滚失败");
        }
      } catch (error) {
        if (error.status === 401) {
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
          this.showError("回滚失败：网络错误", "回滚失败");
        }
      } finally {
        this.scanDetailRollbacking = false;
      }
    },
    async toggleFilter() {
      this.showFilteredOnly = !this.showFilteredOnly;
      await this.loadHistory();
    },
  };
})();
