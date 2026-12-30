(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsOrganize = {
    syncOrganizeState(data) {
      if (!data) return;
      this.organizeEnabled = !!data.organize_enabled;
      if (data.organize_interval) {
        this.organizeInterval = data.organize_interval;
      }
      this.organizeProviderId =
        data.organize_provider_id === null || data.organize_provider_id === undefined
          ? ""
          : data.organize_provider_id;
      this.organizeModelId =
        data.organize_model_id === null || data.organize_model_id === undefined
          ? ""
          : data.organize_model_id;
    },
    async loadOrganizeData() {
      await Promise.all([this.loadOrganizePreview(), this.loadOrganizeHistory()]);
    },
    async loadOrganizePreview() {
      this.organizeLoading = true;
      try {
        const data = await this.auth_fetch("/api/organize/preview");
        this.organizeLoose = data.files || [];
      } catch (error) {
        this.showError("加载待整理文件失败", "智能整理");
      } finally {
        this.organizeLoading = false;
      }
    },
    async resetOrganizeCache() {
      this.organizeResetting = true;
      try {
        const result = await this.auth_fetch("/api/organize/reset", {
          method: "POST",
        });
        if (result.success) {
          this.showSuccess(result.message || "已清空整理缓存", "智能整理");
          await this.loadOrganizePreview();
        } else {
          this.showError(result.message || "操作失败", "智能整理");
        }
      } catch (error) {
        this.showError("操作失败：网络错误", "智能整理");
      } finally {
        this.organizeResetting = false;
      }
    },
    async loadOrganizeHistory() {
      this.organizeHistoryLoading = true;
      try {
        const data = await this.auth_fetch("/api/organize/history?limit=20");
        this.organizeHistory = data.history || [];
      } catch (error) {
        this.organizeHistory = [];
      } finally {
        this.organizeHistoryLoading = false;
      }
    },
    async toggleOrganize(enabled) {
      this.organizeToggling = true;
      try {
        const result = await this.auth_fetch("/api/organize/toggle", {
          method: "POST",
          body: JSON.stringify({ enabled }),
        });
        if (result.success) {
          this.showSuccess(result.message || "已更新", "智能整理");
          await this.loadSystemStatus();
          await this.loadOrganizePreview();
          if (enabled) {
            await this.loadOrganizeHistory();
          }
        } else {
          this.showError(result.message || "切换失败", "智能整理");
        }
      } catch (error) {
        this.showError("切换失败：网络错误", "智能整理");
      } finally {
        this.organizeToggling = false;
      }
    },
    onOrganizeModelChange(payload) {
      if (!payload) return;
      this.organizeProviderId =
        payload.providerId === undefined || payload.providerId === null
          ? ""
          : payload.providerId;
      this.organizeModelId =
        payload.modelId === undefined || payload.modelId === null
          ? ""
          : payload.modelId;
      this.saveOrganizeProvider();
    },
    async saveOrganizeProvider() {
      try {
        const result = await this.auth_fetch("/api/organize/provider", {
          method: "POST",
          body: JSON.stringify({
            provider_id:
              this.organizeProviderId === "" ? null : this.organizeProviderId,
            model_id:
              this.organizeModelId === "" ? null : this.organizeModelId,
          }),
        });
        if (result.success) {
          if (result.organize_model_id !== undefined) {
            this.organizeModelId =
              result.organize_model_id === null ? "" : result.organize_model_id;
          }
          this.showSuccess(result.message || "已更新", "智能整理");
          await this.loadSystemStatus();
        } else {
          this.showError(result.message || "保存失败", "智能整理");
        }
      } catch (error) {
        this.showError("保存失败：网络错误", "智能整理");
      }
    },
    async saveOrganizeInterval() {
      const seconds = parseInt(this.organizeInterval, 10);
      if (!seconds || seconds < 60 || seconds > 86400) {
        this.showError("间隔需在 60-86400 秒之间", "智能整理");
        return;
      }
      this.organizeSaving = true;
      try {
        const result = await this.auth_fetch("/api/organize/interval", {
          method: "POST",
          body: JSON.stringify({ interval: seconds }),
        });
        if (result.success) {
          this.showSuccess(result.message || "已更新", "智能整理");
          await this.loadSystemStatus();
        } else {
          this.showError(result.message || "保存失败", "智能整理");
        }
      } catch (error) {
        this.showError("保存失败：网络错误", "智能整理");
      } finally {
        this.organizeSaving = false;
      }
    },
    async runOrganizeNow() {
      this.organizeRunning = true;
      try {
        const result = await this.auth_fetch("/api/organize/run", {
          method: "POST",
        });
        const data = result.result || {};
        if (result.success) {
          this.showSuccess(
            `整理完成：移动 ${data.moved || 0} 个，跳过 ${data.skipped || 0} 个`,
            "智能整理"
          );
        } else {
          this.showError(result.message || "整理失败", "智能整理");
        }
        // 无论成功失败都展示明细，便于排查
        this.showOrganizeResult(data);
        this.loadHistory();
        this.loadChangeRecords();
        await this.loadSystemStatus();
        await this.loadOrganizePreview();
        await this.loadOrganizeHistory();
      } catch (error) {
        this.showError("整理失败：网络错误", "智能整理");
      } finally {
        this.organizeRunning = false;
      }
    },
    showOrganizeResult(record) {
      if (!record) return;
      this.organizeResult = record;
      this.showOrganizeTimeline = false;
      this.showOrganizeUnprocessed = false;
      this.showOrganizeResultModal = true;
      this.loadOrganizeRecords();
    },
    closeOrganizeResult() {
      this.showOrganizeResultModal = false;
      this.organizeResult = null;
      this.showOrganizeTimeline = false;
      this.showOrganizeUnprocessed = false;
    },
    async loadOrganizeRecords() {
      this.organizeRecordsLoading = true;
      try {
        const runId = this.organizeRunId;
        const url = runId
          ? `/api/organize/records?run_id=${encodeURIComponent(runId)}`
          : "/api/organize/records";
        const data = await this.auth_fetch(url);
        this.organizeRecords = runId
          ? data.records || []
          : this.filterLegacyRecords(data.records || []);
      } catch (error) {
        this.organizeRecords = [];
      } finally {
        this.organizeRecordsLoading = false;
      }
    },
    filterLegacyRecords(records) {
      const result = this.organizeResult;
      if (!result) return records;
      const normalize = (value) => String(value || "").replace(/\\/g, "/");
      const targets = new Set();
      (result.items || []).forEach((item) => {
        if (item && item.to) targets.add(normalize(item.to));
      });
      if (targets.size) {
        return records.filter((record) => {
          return (
            targets.has(normalize(record.relative_path || record.path)) ||
            targets.has(normalize(record.path))
          );
        });
      }
      if (result.path) {
        // 从「变更记录」直接打开单条旧记录时，仅展示该条
        return records.filter((record) => normalize(record.path) === normalize(result.path));
      }
      // 整理运行结果但没有成功变更：本次没有变更记录
      return this.organizeResultIsRun ? [] : records;
    },
    async restoreOrganizeAll() {
      const active = (this.organizeRecords || []).filter(
        (record) => record && !record.rollback && record.path
      );
      if (!active.length || this.organizeRestoring) return;
      const confirmed = await this.confirm({
        title: "还原全部整理结果",
        message: `确认还原当前明细中的 ${active.length} 个文件？文件将移回整理前的位置。`,
        danger: true,
      });
      if (!confirmed) return;
      this.organizeRestoring = true;
      try {
        const payload = {
          scope: "records",
          paths: active.map((record) => record.path),
        };
        if (this.organizeRunId) payload.run_id = this.organizeRunId;
        const result = await this.auth_fetch("/api/organize/restore", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        if (result.success) {
          this.showSuccess(
            `已还原 ${result.restored || 0} 个文件${result.skipped ? `，跳过 ${result.skipped} 个` : ""}`,
            "智能整理"
          );
        } else {
          this.showError(result.message || "还原失败", "智能整理");
        }
        await Promise.all([this.loadOrganizeRecords(), this.loadOrganizePreview()]);
        this.loadHistory();
        this.loadChangeRecords();
      } catch (error) {
        this.showError("还原失败：网络错误", "智能整理");
      } finally {
        this.organizeRestoring = false;
      }
    },
    async restoreOrganize(scope, show, season, record) {
      const payload = { scope };
      if (this.organizeRunId) {
        payload.run_id = this.organizeRunId;
      }
      let label = "该剧集";
      if (scope === "file") {
        payload.path = record.path;
        label = record.original || "该文件";
      } else if (scope === "season") {
        payload.media_type = show.media_type;
        payload.show_name = show.show_name;
        payload.season_name = season.season_name;
        label = `${show.show_name || ""} ${season.season_name || ""}`.trim() || "该季";
      } else {
        payload.media_type = show.media_type;
        payload.show_name = show.show_name;
      }
      const confirmed = await this.confirm({
        title: "还原 AI 整理结果",
        message: `确认还原「${label}」的 AI 整理结果？文件将移回整理前的位置。`,
        danger: true,
      });
      if (!confirmed) {
        return;
      }
      this.organizeRestoring = true;
      try {
        const result = await this.auth_fetch("/api/organize/restore", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        if (result.success) {
          this.showSuccess(
            `已还原 ${result.restored || 0} 个文件${result.skipped ? `，跳过 ${result.skipped} 个` : ""}`,
            "智能整理"
          );
        } else {
          this.showError(result.message || "还原失败", "智能整理");
        }
        await Promise.all([this.loadOrganizeRecords(), this.loadOrganizePreview()]);
        this.loadHistory();
        this.loadChangeRecords();
      } catch (error) {
        this.showError("还原失败：网络错误", "智能整理");
      } finally {
        this.organizeRestoring = false;
      }
    },
  };
})();
