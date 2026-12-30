(function () {
  window.Embress = window.Embress || {};

  window.Embress.data = {
    // 认证相关
    isAuthenticated: false,
    accessKey: "",
    authLoading: false,
    authError: "",

    // 选项卡与导航
    activeTab: "dashboard",
    tabHistory: [],
    navIndicatorLeft: 0,
    navIndicatorWidth: 0,
    navIndicatorReady: false,
    navFlowDir: "right",

    // 主题
    theme: "light",

    // AI 重命名
    showAiModal: false,
    aiModalTab: "bindings",
    aiStatus: {
      configured: false,
      model: "",
      base_url: "",
      bindings: 0,
      provider_count: 0,
      default_provider: null,
    },
    aiBindings: [],
    newAiPath: "",
    newAiProviderId: "",
    newAiModelId: "",
    aiLoading: false,

    // AI 命令式重命名
    customPath: "",
    customPrompt: "",
    customProviderId: "",
    customModelId: "",
    customPlanning: false,
    customPlanItems: [],
    customPlanError: "",
    customPlanMessage: "",
    customPlanModel: "",
    customPlanDirectory: "",
    customPlanFilterAction: "all",
    customPlanFilterShow: "all",
    customApplying: false,
    customApplyResult: null,

    // AI 供应商与模型
    showProviderModal: false,
    aiProviders: [],
    aiProviderForm: {
      id: null,
      name: "",
      base_url: "",
      api_key: "",
      enabled: true,
      is_default: false,
    },
    aiProviderEditing: false,
    aiProviderSelectedId: null,
    aiSaving: false,
    aiModelInputs: {},
    aiModelTestResults: {},
    aiModelTestingKey: "",
    aiModelBusyKey: "",
    aiModelEditingId: null,
    aiModelEditName: "",
    aiFetchingProviderId: null,
    aiFetchResults: {},

    // 智能整理
    organizeEnabled: false,
    organizeProviderId: "",
    organizeModelId: "",
    organizeInterval: 3600,
    organizeLoose: [],
    organizeLoading: false,
    organizeToggling: false,
    organizeSaving: false,
    organizeRunning: false,
    organizeHistory: [],
    organizeHistoryLoading: false,
    organizeResetting: false,
    showOrganizeResultModal: false,
    showOrganizeTimeline: false,
    showOrganizeUnprocessed: false,
    organizeResult: null,
    organizeRecords: [],
    organizeRecordsLoading: false,
    organizeRestoring: false,

    // 系统状态
    systemStatus: null,
    // 初始即为加载中：避免 F5 后、首次请求发出前先闪出矮小的空状态导致布局抖动
    statusLoading: true,
    lastScanResult: null,
    lastEffectScanResult: null,
    showScanDetailModal: false,
    scanDetailRecord: null,
    scanDetailRollbacking: false,

    showScanIntervalModal: false,
    scanInterval: 600,
    scanIntervalLoading: false,
    scanIntervalError: "",
    // 扫描相关
    scanLoading: false,

    // 历史记录
    history: [],
    historyLoading: false,

    // 变更记录
    showsChangeList: [],
    selectedShow: {
      media_type: null,
      show_name: null,
    },
    selectedShowRecords: [],
    selectedTypeFilter: "all",
    recordsLoading: false,
    groupBy: "type",
    typeOrder: [
      "rename",
      "move",
      "organize",
      "subtitle_rename",
      "audio_rename",
      "picture_rename",
      "nfo_delete",
      "file_delete",
    ],
    // 日志相关
    logFiles: [],
    selectedLogFile: null,
    logContent: "",
    logsLoading: false,
    logContentLoading: false,
    logContentError: "",
    showSubPathModal: false,
    showSubPathRollbackModal: false,
    subPath: "",
    subScanLoading: false,

    showWhitelistModal: false,
    whitelistFiles: [],
    deleteFromWhitelistLoading: false,
    showRegexModal: false,
    regexPatterns: {
      season_episode: [],
      episode_only: [],
    },
    regexLoading: false,
    regexSaving: false,
    regexError: "",

    showRegexDebugModal: false,
    debugFileName: "",
    debugResults: [],
    debugLoading: false,

    newWhitelistPath: "",
    newWhitelistItems: [],
    submitWhitelistLoading: false,
    whitelistCheckLoading: false,

    // 媒体库目录选择器
    pickerVisible: false,
    pickerMode: "any",
    pickerCurrent: "",
    pickerParent: null,
    pickerDirs: [],
    pickerFiles: [],
    pickerLoading: false,
    pickerError: "",
    pickerKeyword: "",
    pickerTruncated: false,
    pickerHasLoaded: false,

    showModal: false,
    modalType: "info",
    modalTitle: "提示",
    modalContent: "这是一条消息",
    modalIcon: "bi-info-circle",
    hasCancel: false,
    confirmCallback: null,
    toasts: [],
    toastId: 0,
    pendingConfirmResolve: null,
    showSearchQuery: "",
    filteredShowsChangeList: [],
    showFilteredOnly: false,
  };
})();
