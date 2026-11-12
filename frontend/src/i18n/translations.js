import { fuelTranslations } from "./fuelTranslations";
import { dispatchTranslations } from "./dispatchTranslations";
import { dataTranslations } from "./dataTranslations";

export const translations = {
  EN: {
    coal: {
      commodity: "Coal", mineName: "Coal Surface Operations",
      romProduction: "ROM Coal Production", productCoal: "Product Coal",
      wasteMovement: "Waste Movement", strippingRatio: "Stripping Ratio",
      coalRecovery: "Coal Recovery", quality: "Coal Quality", ash: "Ash",
      moisture: "Moisture", calorificValue: "Calorific Value",
      chpp: "Coal Handling / Preparation Plant",
      fleetAvailability: "Availability",
      plantAvailability: "Coal Handling / Preparation Plant",
      loadExecutiveDemo: "Load Executive Demo",
      specificationCompliance: "Product Specification Compliance",
    },
    common: {
      appName: "Mine Manager AI",
      loading: "Loading...",
      preparing: "Preparing...",
      save: "Save",
      cancel: "Cancel",
      close: "Close",
      refresh: "Refresh",
      export: "Export",
      download: "Download",
      status: "Status",
      date: "Date",
      mine: "Mine",
      language: "Language",
      english: "English",
      mongolian: "Монгол",
      yes: "Yes",
      no: "No",
      none: "None",
      notAvailable: "Not available",
      noData: "No data available",
      current: "Current",
      target: "Target",
      actual: "Actual",
      plan: "Plan",
      variance: "Variance",
      trend: "Trend",
      forecast: "Forecast",
      drivers: "Drivers",
      recommendations: "Recommendations",
      details: "Details",
      viewDetails: "View Details",
      updated: "Updated",
      critical: "Critical",
      high: "High",
      medium: "Medium",
      low: "Low",
      normal: "Normal",
      good: "Good",
      warning: "Warning",
      healthy: "Healthy",
      improving: "Improving",
      stable: "Stable",
      declining: "Declining",
      unknown: "Unknown",
    },

    login: {
      logoAlt: "Mine Manager AI Logo",
      brandSubtitle: "Executive Operations Intelligence Platform",
      commercialMvp: "Commercial MVP · Version 1.0",
      heroTitle: "Transform operational data into executive decisions.",
      heroTagline: "Monitor. Analyze. Act.",
      brandSupport:
        "Secure AI-powered operational intelligence for modern mining companies.",
      brandFooter: "Secure Pilot Access · Built for Mine Leaders",
      welcomeBack: "Welcome Back",
      dashboardAccess: "Sign in to access your Executive Dashboard.",
      emailAddress: "Email Address",
      password: "Password",
      passwordPlaceholder: "Enter password",
      rememberMe: "Remember Me",
      forgotPassword: "Forgot Password?",
      signIn: "Sign In",
      signingIn: "Signing in...",
      unableToSignIn: "Unable to sign in",
      invalidCredentials: "Invalid email or password",
      networkError: "Network Error",
      secureAccess: "Secure Access",
      securityDescription:
        "JWT Authentication · Role-Based Access Control",
    },
 
    navigation: {
      dashboard: "Dashboard",
      uploadReports: "Upload Reports",
      production: "Production",
      fleet: "Fleet",
      plant: "Plant",
      safety: "Safety",
      executiveActions: "Executive Actions",
      executiveReports: "Executive Reports",
      reports: "Reports",
      userManagement: "User Management",
      auditTrail: "Audit Trail",
      systemHealth: "System Health",
      security: "Security",
      settings: "Settings",
      supportDiagnostics: "Support Diagnostics",
      logout: "Logout",
    },
 
    dashboard: {
      title: "Executive Command Center",
      mineHealth: "Mine Health",
      priorityActions: "Priority Actions",
      aiDailyBriefing: "AI Daily Briefing",
      executiveInsights: "Executive Insights",
      predictiveIntelligence: "Predictive Intelligence",
      operationalPerformance: "Operational Performance",
      lastUpdated: "Last Updated",
 
      updatingDashboard: "Updating dashboard...",
      updatingKpis: "Updating KPI values and executive insights...",
      applyingScenario: "Applying scenario:",
      loadingScenario: "Loading scenario:",
      updating: "Updating",
      loadingKpi: "Loading KPI analysis...",
      preparingKpi: "Preparing drivers, recommendations, and forecast...",
      loadingKpiDetails: "Loading KPI details...",
      unableToPrepareKpi: "Unable to prepare the KPI analysis.",
 
      company: "Company",
      mine: "Mine",
      timezone: "Timezone",
      language: "Language",
      live: "Live",
      demo: "Demo",
      demoLoaded: "Demo Loaded",
      active: "Active",
      load: "Load",
      executive: "Executive",
      reset: "Reset",
      dayShift: "Day Shift",
 
      selectScenario: "Select demo scenario",
      highPerformingMine: "High Performing Mine",
      fleetBreakdown: "Fleet Breakdown",
      plantBottleneck: "Plant Bottleneck",
      safetyIncident: "Safety Incident",
      weatherDelay: "Heavy Rain / Weather Delay",
      winterOperations: "Winter Operations",
 
      stable: "Stable",
      excellent: "Excellent",
      highPriority: "High Priority",
      watch: "Watch",
      criticalReview: "Critical Review",
      weatherWatch: "Weather Watch",
      winterWatch: "Winter Watch",
      high: "High",
      medium: "Medium",
      low: "Low",
 
      overallOperationalHealth: "Overall Operational Health",
      mineHealthTrend: "Mine Health Trend",
      minorRisks: "Minor risks identified",
      attentionRequired: "Management attention required",
      versusLastWeek: "versus last week",
      versusYesterday: "vs yesterday",
 
      keyPerformanceIndicators: "Key Performance Indicators",
      viewAllKpis: "View All KPIs",
      orePerformance: "Ore Performance",
      wasteMovement: "Waste Movement",
      fleetPerformance: "Fleet Performance",
      plantPerformance: "Plant Performance",
      processKpi: "Process KPI",
      safetyIncidents: "Safety Incidents",
      target: "Target",
      availability: "Availability",
      throughput: "Throughput",
      score: "Score",
      actionRequired: "Action Required",
      openKpiAnalysis: "Open {title} analysis",
      openOperationalDetails: "Open {title} operational details",
      last7Days: "Last 7 Days",
 
      viewAllActions: "View All Actions",
      viewFullBriefing: "View Full Briefing",
      leadershipFocus: "Leadership Focus",
      riskHeatMap: "Risk Heat Map",
      reviewRisks: "Review Risks",
      riskLow: "Low Risk",
      riskHigh: "High Risk",
      riskLowLabel: "Low",
      riskMediumLabel: "Medium",
      riskHighLabel: "High",
      riskExtremeLabel: "Extreme",
      riskProduction: "Production",
      riskEquipment: "Equipment",
      riskSafety: "Safety",
      riskGeotechnical: "Geotechnical",
      riskExternal: "External",
 
      dayMon: "Mon",
      dayTue: "Tue",
      dayWed: "Wed",
      dayThu: "Thu",
      dayFri: "Fri",
      daySat: "Sat",
      daySun: "Sun",
 
      dueToday: "Due Today",
      dueTomorrow: "Due Tomorrow",
      dueJul24: "Due Jul 24",
      kpiHint: "Select any KPI card to open its operational detail page.",
 
      liveSummaryUnavailable: "Live executive summary unavailable",
      liveSummaryUnavailableMessage:
        "The latest live KPI summary could not be loaded. Existing dashboard content is preserved.",
      retryExecutiveSummary: "Retry Executive Summary",
      analyticsUnavailable: "Shared analytics unavailable",
      analyticsUnavailableMessage:
        "Trend analytics could not be loaded. Core dashboard KPIs remain available.",
      retryAnalytics: "Retry Analytics",
      liveSummaryLoadError: "Unable to load the latest live executive KPI summary.",
      sharedAnalyticsLoadError: "Unable to load shared analytics.",
 
      executiveDemoLoaded: "Executive Demo Loaded",
      scenarioLoadedSuccessfully: "scenario loaded successfully.",
      demoLoadFailed: "Demo Load Failed",
      checkBackendAndRetry: "Check the backend connection and try again.",
      restoringLiveView: "Restoring live dashboard...",
      demoReset: "Demo Reset",
      restoredToLiveView: "Dashboard restored to live view.",
      resetFailed: "Reset Failed",
 
      scenarioContent: {
        highPerforming: {
          priorityAction:
            "Maintain high performance while monitoring fatigue and equipment stress",
          riskMessage:
            "Mine is exceeding plan across key operating areas. Main risk is sustaining performance without increasing fatigue or equipment wear.",
        },
        fleetBreakdown: {
          priorityAction:
            "Launch the fleet recovery plan and prioritize repairs on the highest-downtime trucks",
          riskMessage:
            "Fleet availability has declined to 68.8%, fleet utilization is 71.1%, and average breakdown duration has increased to 9.0 hours per truck. Production and maintenance recovery require coordinated management action.",
        },
        plantBottleneck: {
          priorityAction: "Review crusher and mill bottleneck constraints",
          riskMessage:
            "Plant throughput is below target. Processing bottleneck may impact daily production delivery.",
        },
        safetyIncident: {
          priorityAction:
            "Complete safety incident review and corrective action verification",
          riskMessage:
            "A recordable safety incident has been detected. Immediate leadership review is required.",
        },
        weatherDelay: {
          priorityAction:
            "Adjust mine plan for weather delay and prioritize safe haul road recovery",
          riskMessage:
            "Heavy rain is reducing haul road conditions, lowering fleet productivity and delaying waste movement. Focus on road maintenance, water management, and safe operating controls.",
        },
        winterOperations: {
          priorityAction:
            "Stabilize winter operating rhythm and confirm cold-weather equipment readiness",
          riskMessage:
            "Winter conditions are reducing equipment productivity and haulage efficiency. Main risks include cold starts, icy haul roads, reduced shift productivity, and increased maintenance demand.",
        },
        stable: {
          priorityAction: "Maintain current operating discipline",
          riskMessage: "No major operational risks detected from current demo data.",
          liveRiskMessage:
            "No major operational risks detected from current KPI thresholds.",
        },
      },
 
      briefings: {
        live:
          "{mineName} is currently operating with a Mine Health Score of {mineHealthScore}. Ore performance is {orePerformance}%, waste movement is {wastePerformance}%, fleet utilization is {fleetPerformance}%, plant performance is {plantPerformance}%, and safety incidents are {safetyIncidents}.",
        highPerforming:
          "{scenario}: {mineName} is exceeding plan across major operating areas with a Mine Health Score of {mineHealthScore}. Ore improved {oreTrend}, waste improved {wasteTrend}, and fleet performance remains strong. Leadership should focus on sustaining discipline while monitoring fatigue, equipment stress, and overproduction risk.",
        fleetBreakdown:
          "{scenario}: {mineName} is experiencing reduced haulage capacity. Fleet utilization has fallen to {fleetPerformance}%, changing {fleetTrend} versus yesterday. Maintenance recovery planning and equipment availability should be treated as today’s operating priority.",
        plantBottleneck:
          "{scenario}: Processing performance is constraining the operation. Plant performance has fallen to {plantPerformance}%, changing {plantTrend} versus yesterday. The immediate focus should be crusher, mill, and throughput constraint recovery.",
        safetyIncident:
          "{scenario}: A recordable safety incident has been detected. Leadership focus should shift immediately to incident review, corrective action verification, and visible field leadership.",
        weatherDelay:
          "{scenario}: Operations are under weather-related pressure. Ore delivery and waste movement are below plan, with waste movement changing {wasteTrend} versus yesterday. Leadership should prioritize road recovery, water management, and safe operating controls.",
        winterOperations:
          "{scenario}: {mineName} is operating under cold-weather constraints. Fleet productivity is changing {fleetTrend}, and waste movement is below plan. Leadership should focus on cold-start readiness, haul road ice controls, shift productivity, and maintenance response capacity.",
        stable:
          "{mineName} is operating within expected demo thresholds. Continue monitoring production, fleet, plant, safety, and workforce indicators.",
      },
 
      staticPriorityActions: {
        reviewLoadingConstraints:
          "Review loading constraints during the daily operating review",
        confirmMaintenanceRecovery:
          "Confirm maintenance recovery plan for critical equipment",
      },
 
      kpiDefinitions: {
        ore: {
          name: "Ore Performance",
          driver1: "Ore delivery against the daily mine plan",
          driver2: "Fleet availability and loading-unit productivity",
          driver3: "Crusher feed continuity and material quality",
          recommendation1:
            "Protect the highest-value ore movements in the next shift plan.",
          recommendation2:
            "Review loading and hauling constraints during the daily operating review.",
          recommendation3:
            "Confirm crusher feed continuity and stockpile readiness.",
        },
        waste: {
          name: "Waste Movement",
          driver1: "Haul road conditions and travel-cycle efficiency",
          driver2: "Waste fleet allocation and dispatch discipline",
          driver3: "Dump availability and dozer support",
          recommendation1:
            "Prioritize constrained waste routes and restore haul-road conditions.",
          recommendation2:
            "Rebalance trucks between ore and waste based on the shift bottleneck.",
          recommendation3:
            "Confirm dump capacity and dozer coverage before the next shift.",
        },
        fleet: {
          name: "Fleet Performance",
          driver1: "Mobile-equipment availability and unplanned downtime",
          driver2: "Queue time, idle time, and dispatch effectiveness",
          driver3: "Operator coverage and shift-change losses",
          recommendation1:
            "Assign owners to the top equipment downtime events.",
          recommendation2:
            "Review dispatch exceptions and excessive queue time.",
          recommendation3:
            "Protect fleet availability through the next maintenance window.",
        },
        plant: {
          name: "Plant Performance",
          driver1: "Crusher and mill operating availability",
          driver2: "Feed continuity, blend stability, and ore characteristics",
          driver3: "Planned and unplanned processing delays",
          recommendation1:
            "Review the largest throughput loss with the processing superintendent.",
          recommendation2:
            "Stabilize feed blend and stockpile replenishment.",
          recommendation3:
            "Confirm recovery actions for the next constrained plant asset.",
        },
        safety: {
          name: "Safety Incidents",
          driver1: "Critical-control verification and field leadership",
          driver2: "Changes in operating conditions and task risk",
          driver3: "Quality and closure of corrective actions",
          recommendation1:
            "Verify critical controls for the next shift's highest-risk activities.",
          recommendation2:
            "Escalate overdue safety actions to the responsible leader.",
          recommendation3:
            "Confirm visible field leadership in active work areas.",
        },
        mineHealth: {
          name: "Mine Health Score",
          driver1: "Production performance against plan",
          driver2: "Fleet and plant operating stability",
          driver3: "Safety performance and critical-risk exposure",
          recommendation1:
            "Prioritize the largest negative contributor to the Mine Health Score.",
          recommendation2:
            "Coordinate cross-functional recovery actions across operations and maintenance.",
          recommendation3:
            "Monitor leading indicators and confirm accountable action owners.",
        },
      },
 
      kpiDetailDynamic: {
        executiveInsight:
          "{mineName} {kpiName} is currently {currentValue}{unit} against a target of {target}{unit}. Under the {scenario} scenario, the main leadership focus is to protect operating discipline while addressing the most material constraint reflected in this KPI.",
        forecastHigh:
          "Without immediate corrective action, this KPI may continue to weaken during the next operating period.",
        forecastMedium:
          "Performance can recover toward target if the recommended actions are completed during the next shift cycle.",
        forecastLow:
          "Current performance is expected to remain stable if operating controls and planned actions are sustained.",
      },
    },
 
    executiveInsights: {
      "ariaLabel": "AI Executive Insights",
      "eyebrow": "Decision Support Intelligence",
      "title": "AI Executive Insights",
      "demoScenario": "Demo Scenario",
      "liveIntelligence": "Live Intelligence",
      "noHeadline": "No executive insight headline is currently available.",
      "reportingPeriodUnavailable": "Reporting period unavailable",
      "insightsCount": "{count} executive insights",
      "refreshAria": "Refresh executive insights",
      "loading": "Loading AI executive insights...",
      "unavailable": "Executive insights unavailable",
      "loadError": "Unable to load AI executive insights.",
      "empty": "No executive insights are currently available.",
      "executiveHeadline": "Executive Headline",
      "scenarios": {
        "highPerformingMine": "High Performing Mine",
        "fleetBreakdown": "Fleet Breakdown",
        "plantBottleneck": "Plant Bottleneck",
        "safetyIncident": "Safety Incident",
        "weatherDelay": "Heavy Rain / Weather Delay",
        "winterOperations": "Winter Operations"
      }
    },
 
    predictionSummary: {
      "ariaLabel": "Predictive Intelligence",
      "sprintLabel": "Sprint 10.19",
      "title": "Predictive Intelligence",
      "subtitle": "Short-term operational forecasts for the next three shifts.",
      "forecastGenerated": "Forecast generated",
      "notGenerated": "Not generated",
      "refreshing": "Refreshing",
      "refreshForecasts": "Refresh forecasts",
      "loadingTitle": "Loading Predictive Intelligence",
      "loadingMessage": "Analysing recent KPI performance and generating three-shift forecasts.",
      "errorTitle": "Forecasts could not be loaded",
      "loadError": "Unable to load Predictive Intelligence.",
      "tryAgain": "Try again",
      "executiveForecast": "Executive Forecast",
      "executiveForecastOutlook": "Executive Forecast Outlook",
      "forecastHorizon": "Forecast horizon: next three operational shifts",
      "overallConfidence": "Overall confidence",
      "availableForecasts": "Available forecasts",
      "dataQuality": "Data quality",
      "outlook": {
        "improving": "Improving",
        "attentionRequired": "Attention Required",
        "stable": "Stable",
        "insufficientData": "Insufficient Data",
        "unavailable": "Unavailable"
      },
      "dataQualityStatus": {
        "good": "Good",
        "fair": "Fair",
        "poor": "Poor",
        "complete": "Complete",
        "partial": "Partial",
        "limited": "Limited",
        "unavailable": "Unavailable",
        "unknown": "Unknown"
      }
    },
 
    predictionCard: {
      "operationalKpi": "Operational KPI",
      "current": "Current",
      "threeShiftChange": "3-shift change",
      "percentagePoints": "pp",
      "nextShift": "Next shift",
      "shiftPlus2": "Shift +2",
      "shiftPlus3": "Shift +3",
      "forecastConfidence": "Forecast confidence",
      "confidenceAria": "Forecast confidence {confidence}%",
      "historyPoints": "Based on {count} historical points",
      "forecastUnavailable": "Forecast unavailable",
      "additionalHistoryRequired": "Additional historical KPI data is required before a forecast can be generated.",
      "trend": {
        "improving": "Improving",
        "declining": "Declining",
        "stable": "Stable",
        "unavailable": "Unavailable"
      },
      "ribbon": {
        "unavailable": "Unavailable",
        "executiveFocus": "Executive Focus",
        "criticalForecast": "Critical Forecast",
        "improving": "Improving",
        "watchList": "Watch List"
      },
      "health": {
        "unavailable": "Unavailable",
        "healthy": "Healthy",
        "watch": "Watch",
        "critical": "Critical"
      }
    },
 
    predictionRecommendation: {
      "title": "AI Recommended Action",
      "expectedBenefit": "Expected benefit",
      "suggestedOwner": "Suggested owner",
      "status": {
        "dataRequired": "Data Required",
        "priorityAction": "Priority Action",
        "maintainMomentum": "Maintain Momentum",
        "monitor": "Monitor",
        "maintainControls": "Maintain Controls",
        "executiveReview": "Executive Review",
        "validateForecast": "Validate Forecast"
      },
      "owner": {
        "dataReporting": "Data and Reporting Team",
        "miningOperations": "Mining Operations",
        "maintenanceDispatch": "Maintenance and Dispatch",
        "processingOperations": "Processing Operations",
        "hseOperations": "HSE and Operations",
        "mineManagement": "Mine Management Team",
        "operationalOwner": "Operational Owner"
      },
      "dataRequired": {
        "action": "Load additional historical KPI data before taking forecast-based action.",
        "benefit": "Improve forecast reliability and enable operational recommendations."
      },
      "ore": {
        "declining": {
          "action": "Review shovel availability, ore exposure, mining sequence, and crusher feed constraints before the next shift.",
          "benefit": "Reduce the forecast production decline and protect ore delivery against plan."
        },
        "improving": {
          "action": "Maintain the current ore mining sequence and monitor shovel and crusher performance.",
          "benefit": "Sustain production performance while protecting the current operating rhythm."
        },
        "stable": {
          "action": "Confirm ore exposure, shovel allocation, and crusher feed readiness for the next three shifts.",
          "benefit": "Prevent stable performance from moving into a declining production trend."
        }
      },
      "waste": {
        "declining": {
          "action": "Review truck allocation, haul-road delays, dump access, and waste movement priorities.",
          "benefit": "Protect waste stripping progress and reduce schedule disruption."
        },
        "stable": {
          "action": "Maintain current truck allocation and continue monitoring haul-road and dump constraints.",
          "benefit": "Keep waste movement aligned with the short-term mining plan."
        }
      },
      "fleet": {
        "declining": {
          "action": "Prioritize critical truck maintenance, review dispatch delays, and investigate utilization losses before the next shift.",
          "benefit": "Recover fleet capacity and reduce the predicted deterioration in availability and utilization."
        },
        "improving": {
          "action": "Maintain current dispatch and maintenance controls while monitoring equipment reliability.",
          "benefit": "Sustain fleet performance and protect production capacity."
        },
        "stable": {
          "action": "Review truck availability, utilization, idle time, and upcoming maintenance exposure.",
          "benefit": "Prevent stable fleet performance from moving into decline."
        }
      },
      "plant": {
        "declining": {
          "action": "Review throughput bottlenecks, recovery losses, feed variability, and planned plant downtime.",
          "benefit": "Reduce the forecast performance loss and protect processing output."
        },
        "stable": {
          "action": "Maintain current operating settings and monitor throughput, recovery, and feed stability.",
          "benefit": "Sustain plant performance through the forecast period."
        }
      },
      "safety": {
        "declining": {
          "action": "Review incidents, near misses, critical-risk controls, and supervisor field verification before the next shift.",
          "benefit": "Strengthen preventive controls and reduce exposure to high-consequence risk."
        },
        "stable": {
          "action": "Maintain current critical-risk controls and continue monitoring leading safety indicators.",
          "benefit": "Preserve strong safety performance through the forecast period."
        }
      },
      "health": {
        "declining": {
          "action": "Review the declining KPI drivers and assign owners to the highest-risk operational constraints.",
          "benefit": "Stabilize overall Mine Health before the decline affects multiple operating areas."
        },
        "improving": {
          "action": "Maintain the current operating rhythm and continue monitoring the leading KPI drivers.",
          "benefit": "Sustain the improving Mine Health position."
        },
        "stable": {
          "action": "Review the leading KPI drivers and maintain focus on production, fleet, plant, and safety controls.",
          "benefit": "Prevent a stable Mine Health forecast from moving into decline."
        }
      },
      "generic": {
        "declining": {
          "action": "Review the operational drivers behind the forecast decline and assign a corrective action owner.",
          "benefit": "Reduce the predicted KPI deterioration over the next three shifts."
        },
        "monitor": {
          "action": "Maintain current controls and monitor the KPI during the next three shifts.",
          "benefit": "Protect current performance and identify early deterioration."
        },
        "validate": {
          "action": "Validate the underlying data and review the forecast before taking action.",
          "benefit": "Improve decision quality by confirming the forecast inputs."
        }
      }
    },
 
    predictionSparkline: {
      "current": "Current",
      "forecastTrendAria": "Three-shift forecast trend",
      "noForecastAvailable": "No forecast available"
    },
 
    executiveForecastRiskStrip: {
      "ariaLabel": "Executive Forecast Summary",
      "eyebrow": "Executive Forecast Summary",
      "attentionRequired": "Operational attention required",
      "stablePosition": "Forecast position is stable",
      "kpisAtRisk": "KPIs at risk",
      "onWatch": "On watch",
      "improving": "Improving",
      "primaryRisks": "Primary risks",
      "noNegativeForecast": "No negative three-shift forecast identified.",
      "overallConfidence": "Overall confidence",
      "percentagePoints": "pp",
      "confidenceAria": "Overall forecast confidence"
    },
 
    executiveAiInsightCard: {
      "defaultTitle": "AI Executive Insight",
      "severity": {
        "critical": "Critical",
        "high": "High Priority",
        "medium": "Medium Priority",
        "low": "Low Priority",
        "unavailable": "Priority Unavailable"
      },
      "executiveSummary": "Executive Summary",
      "noExecutiveInterpretation": "Executive interpretation is not currently available for this KPI.",
      "performance": "Performance",
      "variance": "Variance",
      "performanceTrend": "Performance Trend",
      "noTrendInformation": "Trend information is not currently available.",
      "likelyDriver": "Likely Driver",
      "noDriverIdentified": "No material operating driver identified.",
      "estimatedImpact": "Estimated Impact",
      "noNegativeImpact": "No material negative impact estimated.",
      "recommendedPriority": "Recommended Management Priority",
      "continueMonitoring": "Continue monitoring operational performance.",
      "ruleBasedEstimate": "Rule-based estimate",
      "sourceBase": "Operational KPI trends, configured targets",
      "and": "and",
      "confidenceAria": "Executive insight confidence"
    },
 
    executiveKpiDetail: {
      "title": "Executive KPI Analysis",
      "kpiDetail": "KPI Detail",
      "liveData": "Live Data",
      "last7Days": "Last 7 Days",
      "generating": "Generating...",
      "exportPdf": "Export PDF",
      "closeAria": "Close KPI detail",
      "dismissExportSuccess": "Dismiss export success message",
      "dismissExportError": "Dismiss export error",
      "exportSuccess": "Executive KPI Analysis PDF downloaded successfully.",
      "exportError": "Unable to generate the Executive KPI PDF.",
      "loadErrorTitle": "Unable to load KPI analysis",
      "retry": "Retry",
      "currentValue": "Current Value",
      "currentPeriod": "Current period",
      "target": "Target",
      "configuredPlan": "Configured plan",
      "change": "Change",
      "versusPreviousPeriod": "Versus previous period",
      "confidence": "Confidence",
      "aiAnalysisConfidence": "AI analysis confidence",
      "performanceTrend": "Performance Trend",
      "dailyValuesSubtitle": "Daily values for the selected period",
      "trendChartAria": "KPI trend chart",
      "noTrendValues": "No trend values available.",
      "historicalAnalysis": "Historical Analysis",
      "operationalDrivers": "Operational Drivers",
      "operationalDriversSubtitle": "Linked operating conditions influencing this KPI",
      "supportingData": "Supporting Data",
      "supportingDataSubtitle": "Evidence used in the KPI analysis",
      "executiveStatus": "Executive Status",
      "noAnalysis": "No KPI analysis is available.",
      "configuredMine": "Configured Mine",
      "medium": "Medium",
      "operationalDriverFallback": "Operational Driver {number}",
      "dayFallback": "Day {number}",
      "statusAria": "KPI status: {status}",
      "status": {
        "unavailable": "Status unavailable",
        "unavailableHeadline": "Performance status cannot be calculated",
        "unavailableDescription": "Current performance or target information is unavailable.",
        "aboveTarget": "Above target",
        "aboveTargetHeadline": "Current performance is above target",
        "aboveTargetDescription": "Performance is {gap}% better than the configured target.",
        "belowTarget": "Below target",
        "belowTargetHeadline": "Current performance is below target",
        "belowTargetDescription": "Performance is {gap}% behind the configured target.",
        "nearTarget": "Near target",
        "nearTargetHeadline": "Current performance is close to target",
        "nearTargetDescription": "Performance is within {threshold}% of the configured target."
      }
    },
 
    executiveRecommendationCard: {
      "defaultTitle": "AI Recommended Actions",
      "aiDecisionSupport": "AI Decision Support",
      "saving": "Saving...",
      "defaults": {
        "operations": "Operations",
        "nextShift": "Next shift",
        "reviewRecommendation": "Review this operational recommendation."
      },
      "priority": {
        "high": "High Priority",
        "medium": "Medium Priority",
        "low": "Low Priority",
        "unavailable": "Priority Unavailable"
      },
      "status": {
        "open": "Open",
        "inProgress": "In Progress",
        "completed": "Completed",
        "blocked": "Blocked"
      },
      "errors": {
        "syncFailed": "Unable to synchronize executive actions.",
        "notSynchronized": "This action has not finished synchronizing with the backend.",
        "updateFailed": "Unable to update the action status."
      },
      "messages": {
        "statusUpdated": "Action status updated to {status}."
      },
      "syncing": "Syncing",
      "collapseAll": "Collapse All",
      "expandAll": "Expand All",
      "actionsCount": "{count} actions",
      "actionProgressSummaryAria": "Action progress summary",
      "executionOverview": "Execution Overview",
      "actionProgressSummary": "Action Progress Summary",
      "completedLower": "completed",
      "totalActions": "Total Actions",
      "overallCompletion": "Overall Completion",
      "actionCompletionProgressAria": "Action completion progress",
      "completedOfActions": "{complete} of {total} actions",
      "linkedTo": "Linked to",
      "linkedRootCause": "Linked Root Cause",
      "expectedOperationalBenefit": "Expected Operational Benefit",
      "actionWorkflow": "Action Workflow",
      "updateActionStatus": "Update action status",
      "statusPersistenceNote": "Status changes are saved to PostgreSQL and remain available after refreshing the browser.",
      "responsibleFunction": "Responsible Function",
      "recommendedTiming": "Recommended Timing",
      "loadingActions": "Loading executive actions",
      "noImmediateActions": "No immediate actions required",
      "synchronizingRecommendations": "Synchronizing AI recommendations with PostgreSQL.",
      "noAdditionalRecommendation": "Current KPI performance does not require an additional AI recommendation."
    },
 
    executiveRootCauseCard: {
      "defaultTitle": "Root Cause Analysis",
      "aiDiagnosticAnalysis": "AI Diagnostic Analysis",
      "collapseAll": "Collapse All",
      "expandAll": "Expand All",
      "identifiedCount": "{count} identified",
      "defaults": {
        "operations": "Operations",
        "operationalConstraint": "Operational constraint"
      },
      "impact": {
        "high": "High Impact",
        "medium": "Medium Impact",
        "low": "Low Impact",
        "unavailable": "Impact Unavailable"
      },
      "confidenceValue": "{confidence}% confidence",
      "confidenceUnavailable": "Confidence unavailable",
      "supportingEvidence": "Supporting Evidence",
      "expectedOperationalImpact": "Expected Operational Impact",
      "responsibleFunction": "Responsible Function",
      "aiConfidence": "AI Confidence",
      "aiConfidenceAria": "AI confidence for {title}",
      "noMaterialRootCauses": "No material root causes detected",
      "noSignificantConstraint": "Current KPI performance does not indicate a significant operational constraint."
    },
 
    historicalAnalysisCard: {
      "defaultTitle": "Historical Analysis",
      "trendLabel": "Trend",
      "rollingAverage": "Rolling Avg",
      "volatilityLabel": "Volatility",
      "previous": "Previous",
      "change": "Change",
      "aiTrendSummary": "AI Trend Summary",
      "summary": "Overall trend is {trend}. Rolling average is {average} with {volatility} volatility.",
      "trend": {
        "stable": "Stable",
        "improving": "Improving",
        "declining": "Declining"
      },
      "volatility": {
        "low": "Low",
        "medium": "Medium",
        "high": "High"
      }
    },
 
    operationalDriversGrid: {
      "defaultTitle": "Operational Drivers",
      "defaultSubtitle": "Linked operating conditions influencing this KPI",
      "defaultEmptyMessage": "Operational driver data is not available for this KPI.",
      "driverFallback": "Operational Driver {number}",
      "driverCountSingle": "{count} driver",
      "driverCountPlural": "{count} drivers",
      "loadingAria": "{title} loading",
      "noAnalysis": "No driver analysis available",
      "noChangeData": "No change data",
      "viewDetails": "View driver details",
      "openDetailsAria": "Open {name} details",
      "impact": {
        "critical": "Critical",
        "high": "High",
        "medium": "Medium",
        "low": "Low",
        "unrated": "Unrated"
      }
    },
 
    supportingDataTable: {
      "defaultTitle": "Supporting Data",
      "defaultSubtitle": "Evidence used in the KPI analysis",
      "defaultEmptyMessage": "Supporting data is not available for this KPI.",
      "rowFallback": "Row {number}",
      "rowCountSingle": "{count} row",
      "rowCountPlural": "{count} rows",
      "export": "Export",
      "exportAria": "Export supporting data",
      "loadingAria": "Supporting data loading",
      "noData": "No supporting data available",
      "date": "Date",
      "actual": "Actual",
      "plan": "Plan",
      "variance": "Variance",
      "percentOfPlan": "% of Plan"
    },
 
    relatedExecutiveActions: {
      "eyebrow": "Connected Executive Intelligence",
      "title": "Related Executive Actions",
      "subtitle": "Live management actions linked to this KPI.",
      "newAction": "New Action",
      "refresh": "Refresh",
      "refreshAria": "Refresh related executive actions",
      "openActionCenter": "Open Action Center",
      "summary": {
        "total": "Total",
        "completion": "Completion"
      },
      "status": {
        "open": "Open",
        "inProgress": "In Progress",
        "completed": "Completed",
        "blocked": "Blocked"
      },
      "priority": {
        "critical": "Critical",
        "high": "High",
        "medium": "Medium",
        "low": "Low"
      },
      "loadingTitle": "Loading executive actions",
      "loadingMessage": "Retrieving live action data for this KPI.",
      "errorTitle": "Unable to load executive actions",
      "retry": "Retry",
      "emptyTitle": "No related executive actions yet",
      "emptyMessage": "Actions created from this KPI will appear here automatically.",
      "untitledAction": "Untitled executive action",
      "updateStatusAria": "Update status for {title}",
      "ownerNotAssigned": "Owner not assigned",
      "noDueDate": "No due date",
      "rootCause": "Root Cause {cause}",
      "expectedBenefit": "Expected Benefit",
      "updatingStatus": "Updating status…"
    },
 
    executiveActionAnalytics: {
      title: "Executive Action Analytics",
      subtitle:
        "Management action performance, accountability, and completion insights.",
 
      refreshAnalytics: "Refresh Analytics",
      refreshing: "Refreshing...",
      retry: "Retry",
 
      completionRate: "Completion Rate",
      completionSubtitle:
        "{completed} of {total} actions completed",
 
      averageDaysToClose: "Average Days to Close",
      averageResolutionTime: "Average action resolution time",
 
      overdueActions: "Overdue Actions",
      overdueActionsSubtitle: "Actions beyond their due date",
 
      criticalActions: "Critical Actions",
      criticalActionsSubtitle: "Actions requiring urgent attention",
 
      priorityDistribution: "Priority Distribution",
      priorityDistributionSubtitle:
        "Current actions grouped by management priority.",
      noPriorityAnalytics: "No priority analytics are available.",
 
      statusDistribution: "Status Distribution",
      statusDistributionSubtitle:
        "Current actions grouped by execution status.",
      noStatusAnalytics: "No status analytics are available.",
 
      topActionOwners: "Top Action Owners",
      topActionOwnersSubtitle:
        "Owners with the highest number of assigned actions.",
      noOwnerAnalytics: "No owner analytics are available.",
 
      topKpiCategories: "Top KPI Categories",
      topKpiCategoriesSubtitle:
        "Operational areas generating the most management actions.",
      noKpiCategoryAnalytics:
        "No KPI category analytics are available.",
 
      priorityCritical: "Critical",
      priorityHigh: "High",
      priorityMedium: "Medium",
      priorityLow: "Low",
 
      statusOpen: "Open",
      statusInProgress: "In Progress",
      statusCompleted: "Completed",
      statusBlocked: "Blocked",
 
      unknown: "Unknown",
    },
 
    executiveActionSummary: {
      executionOverview: "Execution Overview",
      selectCardToFilter:
        "Select a card to filter the executive-action table.",
      summaryFilterActive: "Summary filter active",
 
      totalActions: "Total Actions",
      allExecutiveActions: "All executive actions",
      open: "Open",
      notYetStarted: "Not yet started",
      inProgress: "In Progress",
      currentlyBeingExecuted: "Currently being executed",
      completed: "Completed",
      successfullyClosed: "Successfully closed",
      blocked: "Blocked",
      requiresIntervention: "Requires intervention",
      completionRate: "Completion Rate",
      overallCompletion: "Overall completion",
 
      active: "Active",
      filtering: "Filtering",
      viewActions: "View actions",
 
      executiveActionCompletion: "Executive Action Completion",
      loadingActionProgress: "Loading action progress...",
      actionsCompletedProgress:
        "{completed} of {total} actions completed",
 
      deliveryAccountability: "Delivery & Accountability",
      deliveryDescription:
        "Time-sensitive actions, priority exposure, and closure performance.",
 
      dueToday: "Due Today",
      actionsRequiringAttentionToday:
        "Actions requiring attention today",
      overdue: "Overdue",
      pastDueAndStillActive: "Past due and still active",
      highPriority: "High Priority",
      criticalAndHighActiveActions:
        "Critical and high active actions",
      completedThisMonth: "Completed This Month",
      actionsClosedThisMonth: "Actions closed this month",
      averageCloseTime: "Average Close Time",
      averageDaysCreationToClosure:
        "Average days from creation to closure",
      daysValue: "{value} days",
    },
 
    executiveActionFilters: {
      title: "Filter Executive Actions",
      subtitle:
        "Narrow the table by keyword, status, priority, or owner.",
      clearFilters: "Clear Filters",
      search: "Search",
      searchActions: "Search actions",
      status: "Status",
      allStatuses: "All Statuses",
      open: "Open",
      toDo: "To Do",
      inProgress: "In Progress",
      blocked: "Blocked",
      completed: "Completed",
      priority: "Priority",
      allPriorities: "All Priorities",
      critical: "Critical",
      high: "High",
      medium: "Medium",
      low: "Low",
      owner: "Owner",
      allOwners: "All Owners",
    },
 

    executiveActionDialog: {
      editTitle: "Edit Executive Action",
      createTitle: "Create Executive Action",
      editSubtitle:
        "Update ownership, priority, due date, and execution status.",
      createSubtitle:
        "Create a new operational action for management follow-up.",
      closeDialog: "Close dialog",

      actionDetails: "Action Details",
      actionTitle: "Action title",
      actionTitlePlaceholder:
        "Example: Investigate shovel breakdown",
      actionTitleHelper:
        "Use a clear, outcome-focused action title.",

      description: "Description",
      descriptionPlaceholder:
        "Describe the issue, expected outcome, and important context.",
      characterCount: "{count}/{max} characters",

      ownershipAndExecution:
        "Ownership and Execution",
      actionOwner: "Action owner",
      actionOwnerPlaceholder:
        "Example: Maintenance Superintendent",
      actionOwnerHelper:
        "Person or role accountable for the action.",

      dueDate: "Due date",
      dueDateHelper: "Target completion date.",

      priorityLabel: "Priority",
      priorityHelper:
        "Operational importance of this action.",

      statusLabel: "Status",
      statusHelper:
        "Current execution status.",

      categoryLabel: "Category",
      categoryHelper:
        "Used for filtering and reporting.",

      sourceLabel: "Source",
      sourceEditHelper:
        "How this action was originally created.",
      sourceCreateHelper:
        "New manager-created actions are saved as Manual.",

      liveKpiContext: "Live KPI Context",

      manualActionTitle:
        "Manual executive action",
      manualActionDescription:
        "This action will be recorded as manually created by a manager and will appear in the Executive Action Center after saving.",

      cancel: "Cancel",
      updating: "Updating...",
      creating: "Creating...",
      saveChanges: "Save Changes",
      createAction: "Create Action",

      validation: {
        actionTitleRequired:
          "Action title is required.",
        ownerRequired:
          "Action owner is required.",
        priorityRequired:
          "Priority is required.",
        statusRequired:
          "Status is required.",
        dueDateRequired:
          "Due date is required.",
      },

      priority: {
        critical: "Critical",
        high: "High",
        medium: "Medium",
        low: "Low",
      },

      status: {
        open: "Open",
        toDo: "To Do",
        inProgress: "In Progress",
        blocked: "Blocked",
        completed: "Completed",
      },

      category: {
        geotechnical: "Geotechnical",
        environment: "Environment",
        other: "Other",
      },
    },

    executiveActionKpiContext: {
      linkedKpi: "Linked KPI",
      unknown: "Unknown",
      onTarget: "On Target",
      belowTarget: "Below Target",

      loading:
        "Loading live KPI context...",
      retry: "Retry",
      loadError:
        "Unable to load live KPI context for this executive action.",
      noKpiLinked:
        "No KPI is linked to this executive action.",

      liveKpiContext: "LIVE KPI CONTEXT",
      currentValue: "Current Value",
      target: "Target",
      variance: "Variance",
      relatedActions: "Related Actions",
      primaryRootCause:
        "Primary Root Cause",
      rootCauseUnavailable:
        "Root-cause analysis is not available for this KPI context yet.",

      backToKpiDashboard:
        "Back to KPI Dashboard",
      clearKpiFilter:
        "Clear KPI Filter",
      relatedActionsCount:
        "{count} Related Actions",
    },

    executiveActionTable: {
      changeStatus: "Change status",
      updating: "Updating...",
      untitledAction: "Untitled Executive Action",
      unassigned: "Unassigned",
      operations: "Operations",
      noDueDate: "No due date",
      manual: "Manual",
      overdue: "Overdue",
      editAction: "Edit action",
      deleteAction: "Delete action",
      emptyTitle: "No executive actions found",
      emptyMessage:
        "Create a new action or adjust the filters to display existing actions.",
      showingSingle: "Showing {count} executive action",
      showingPlural: "Showing {count} executive actions",
 
      columns: {
        action: "Action",
        category: "Category",
        priority: "Priority",
        owner: "Owner",
        dueDate: "Due Date",
        status: "Status",
        actions: "Actions",
      },
 
      status: {
        open: "Open",
        inProgress: "In Progress",
        completed: "Completed",
        blocked: "Blocked",
      },
 
      priority: {
        critical: "Critical",
        high: "High",
        medium: "Medium",
        low: "Low",
      },
    },
 
    dynamicKpiNames: {
      mineHealth: "Mine Health",
      oreProduction: "Ore Production",
      wasteMovement: "Waste Movement",
      fleetPerformance: "Fleet Performance",
      plantPerformance: "Plant Performance",
      safetyPerformance: "Safety Performance",
    },
 
    dynamicScenarios: {
      highPerformingMine: "High Performing Mine",
      fleetBreakdown: "Fleet Breakdown",
      plantBottleneck: "Plant Bottleneck",
      safetyIncident: "Safety Incident",
      weatherDelay: "Heavy Rain / Weather Delay",
      winterOperations: "Winter Operations",
    },
 
    dynamicOutlooks: {
      improving: "Improving",
      declining: "Declining",
      stable: "Stable",
      attentionRequired: "Attention Required",
      unavailable: "Unavailable",
    },
 
    production: {
      title: "Production",
      orePlan: "Ore Plan",
      oreActual: "Ore Actual",
      wastePlan: "Waste Plan",
      wasteActual: "Waste Actual",

      operationalIntelligence: "Operational Intelligence",
      productionPerformance: "Production Performance",
      pageSubtitle:
        "Daily ore and waste movement performance against operating plan.",
      reportingDate: "Reporting Date",
      refreshProductionData: "Refresh production data",
      loadingProductionIntelligence:
        "Loading production intelligence...",
      unableToLoadAnalytics:
        "Unable to load production analytics.",

      dailyProductionStatus: "Daily Production Status",
      abovePlan: "Above Plan",
      nearPlan: "Near Plan",
      belowPlan: "Below Plan",
      statusDescriptionAbovePlan:
        "Production delivery is currently meeting or exceeding the operating plan.",
      statusDescriptionNearPlan:
        "Production delivery is close to plan and requires continued operational monitoring.",
      statusDescriptionBelowPlan:
        "Production delivery is currently below plan and requires management attention.",

      oreProduction: "Ore Production",
      wasteMovement: "Waste Movement",
      overallMaterialMovement: "Overall Material Movement",
      ofPlan: "of plan",
      combinedPlanAttainment: "Combined plan attainment",

      keyProductionIndicators: "Key Production Indicators",
      currentShiftPerformance:
        "Current shift performance against operating plan.",
      productionDelivery: "Production Delivery",
      materialMovement: "Material Movement",
      overallPerformance: "Overall Performance",
      planAttainment: "Plan Attainment",
      plan: "Plan",
      actual: "Actual",
      variance: "Variance",

      performanceHistory: "Performance History",
      productionPerformanceTrend:
        "Production Performance Trend",
      trendSubtitle:
        "Actual versus planned production performance over the last 30 days.",
      chartActualAgainstPlan:
        "actual performance against plan, last 30 days",
      thirtyDayTrend: "30 Day Trend",

      ore: "Ore",
      waste: "Waste",
      atOrAbovePlan: "At / Above Plan",
      actualAtOrAbovePlan: "Actual ≥ Plan",
      actualBelowPlan: "Actual < Plan",
    },
 
    fleet: {
      title: "Fleet Performance",

      operationalIntelligence:
        "Operational Intelligence",

      pageDescription:
        "Availability and utilization performance across the operating fleet.",

      reportingDate:
        "Reporting Date",

      unavailable:
        "Unavailable",

      unableToLoad:
        "Unable to load fleet analytics.",

      fleetKpi:
        "Fleet KPI",

      target:
        "Target",

      healthy:
        "Healthy",

      attentionRequired:
        "Attention Required",

      critical:
        "Critical",

      fleetOperatingStatus:
        "Fleet Operating Status",

      combinedPerformanceDescription:
        "Combined availability and utilization performance.",

      availability:
        "Availability",

      utilization:
        "Utilization",

      fleetPerformance:
        "Fleet Performance",

      fleetPerformanceTrend:
        "Fleet Performance Trend",

      chartActualAgainstTarget:
        "actual performance against target, last 30 days",

      actual:
        "Actual",

      variance:
        "Variance",

      atOrAboveTarget:
        "At / Above Target",

      belowTarget:
        "Below Target",

      actualAtOrAboveTarget:
        "Actual ≥ Target",

      actualBelowTarget:
        "Actual < Target",

      truckId:
        "Truck ID",

      intelligence: "Fleet Intelligence",
      sxewCopperOperation: "SX-EW Copper Operation",
      analytics: "Fleet Analytics",
      notPartOfKpiModel:
        "Fleet performance is not part of the configured KPI model for this operation.",
      refreshFleet: "Refresh Fleet",
      analyticsNotEnabled:
        "Fleet analytics are not enabled for this operation",
      noDatasetConfigured:
        "No Fleet dataset is currently configured for this operation profile.",
      activeOperation: "Active operation",
      processingPlantSxew: "Processing Plant / SX-EW",
      moduleStatus: "Module status",
      notApplicable: "Not Applicable",
      relevantOperationalIntelligence:
        "Relevant operational intelligence",
      cathodeProduction: "Cathode Production",
      processPlant: "Process Plant",
      cuRecovery: "Cu Recovery",
      safety: "Safety",
      wasteMovement: "Waste Movement",
      enableLater:
        "Fleet analytics can be enabled later if this customer provides applicable mobile-equipment, maintenance, availability, or utilization data.",
      noDatasetAvailable:
        "No Fleet dataset is currently available for this operation.",
      loadingFleetIntelligence: "Loading Fleet intelligence...",
      unableToLoadTrend: "Unable to load Fleet history.",
      backToDashboard: "Back to Dashboard",
      trendRange: "Fleet trend range",
      thirtyDaySummary: "30-Day Summary",
      ninetyDaySummary: "90-Day Summary",
      oneYearSummary: "1-Year Summary",
      threeYearSummary: "3-Year Summary",
      fiveYearSummary: "5-Year Summary",
      chartActualAgainstTarget90:
        "actual performance against target, last 90 days",
      chartActualAgainstTarget1Y:
        "weekly actual performance against target, last year",
      chartActualAgainstTarget3Y:
        "monthly actual performance against target, last 3 years",
      chartActualAgainstTarget5Y:
        "monthly actual performance against target, last 5 years",
      day: "day",
      days: "days",
      week: "week",
      weeks: "weeks",
      month: "month",
      months: "months",
      daysAtOrAboveTarget: "Days at or above target",
      weeksAtOrAboveTarget: "Weeks at or above target",
      monthsAtOrAboveTarget: "Months at or above target",
      daysBelowTarget: "Days below target",
      weeksBelowTarget: "Weeks below target",
      monthsBelowTarget: "Months below target",
      averageAttainment: "Average attainment",
      lastSevenDayTrend: "Last 7-day trend",
      lastFourWeekTrend: "Last 4-week trend",
      lastThreeMonthTrend: "Last 3-month trend",
      comparedPreviousSevenDays: "Compared with the previous 7 days",
      comparedPreviousFourWeeks: "Compared with the previous 4 weeks",
      comparedPreviousThreeMonths: "Compared with the previous 3 months",
      noHistoricalData: "No historical Fleet data is available for this range.",
      targetsUnavailable: "Fleet targets are not configured for this operation.",
      metricsUnavailable: "Current Fleet KPI values are incomplete for this operation.",
      improving: "Improving",
      declining: "Declining",
      stable: "Stable",
      combinedPerformance: "combined performance",
      vsTarget: "vs target",
      aiConfidence: "AI Confidence",
      aiConfidenceHigh: "High",
      aiConfidenceModerate: "Moderate",
      aiConfidenceSupporting: "Based on available Fleet data",
      aiExecutiveInsight: "AI Executive Insight",
      aiInsightDescription:
        "Management-level interpretation based on available Fleet data.",
      priorityLabel: "Priority",
      aiPriority: {
        high: "High",
        medium: "Medium",
        normal: "Normal",
      },
      whatsHappening: "WHAT'S HAPPENING?",
      whyItMatters: "WHY DOES IT MATTER?",
      likelyContributors: "LIKELY CONTRIBUTORS",
      managementPriority: "MANAGEMENT PRIORITY",
      recommendedManagementPriority: "RECOMMENDED MANAGEMENT PRIORITY",
      aiHappeningBelow: "Fleet performance is below target at",
      aiHappeningOnTarget: "Fleet performance is at or above target at",
      aiWhyBelow:
        "Sustained Fleet performance below target can constrain production delivery and increase unit-cost pressure.",
      aiWhyOnTarget:
        "Maintaining stable Fleet performance protects production delivery and operating-cost performance.",
      aiContributorAvailability: "Fleet availability gap versus target",
      aiContributorUtilization: "Fleet utilization gap versus target",
      aiContributorConstraints: "Fleet operating / maintenance constraints",
      aiManagementPriorityRecovery:
        "Stabilize the underperforming Fleet KPI, verify the operating constraint, and assign a recovery action with an owner and due date.",
      aiManagementPriorityMaintain:
        "Maintain current operating conditions and monitor availability and utilization for early signs of deterioration.",
      aiRecommendedActions: "AI Recommended Actions",
      aiActionsDescription:
        "Convert management attention into executable Fleet follow-up.",
      actionsCountLabel: "actions",
      actionAvailabilityTitle: "Investigate Fleet availability losses",
      actionAvailabilityText:
        "Review the largest availability losses and confirm the maintenance or operating cause.",
      actionUtilizationTitle: "Review Fleet utilization constraints",
      actionUtilizationText:
        "Review utilization performance and confirm the operating constraints affecting productive hours.",
      actionConstraintsTitle: "Verify Fleet operating constraints",
      actionConstraintsText:
        "Confirm equipment, maintenance, dispatch, and operating constraints, then assign the required follow-up.",
      actionStabilityTitle: "Preserve stable Fleet operating conditions",
      actionStabilityText:
        "Confirm the operating conditions supporting target performance and continue monitoring them.",
      priorityHigh: "High",
      priorityMedium: "Medium",
      priorityNormal: "Normal",
      createAction: "Create Action",
      viewAction: "View Action",
      actionCreateError: "Unable to create executive action.",
      actionStatusOpen: "Open",
      actionStatusInProgress: "In Progress",
      actionStatusCompleted: "Completed",
      actionStatusBlocked: "Blocked",
      relatedExecutiveActions: "Related Executive Actions",
      relatedActionsDescription:
        "Track management actions created from Fleet recommendations.",
      openActionCenter: "Open Action Center",
      relatedActionsLoadError: "Unable to load related executive actions.",
      notStarted: "Not started",
      beingExecuted: "Being executed",
      successfullyClosed: "Successfully closed",
      requiresIntervention: "Requires intervention",
      completion: "Completion",
      overallCompletion: "Overall completion",
      executiveActionCompletion: "Executive Action Completion",
      actionsCompleted: "actions completed",
      dataSource: "Data source: Fleet operational records",
      lastUpdated: "Last updated",
      timezone: "Timezone",
    },
 
    plant: {
      title: "Plant Performance",

      operationalIntelligence:
        "Operational Intelligence",

      pageDescription:
        "Throughput and recovery performance against operating targets.",

      reportingDate:
        "Reporting Date",

      unavailable:
        "Unavailable",

      unableToLoad:
        "Unable to load plant analytics.",
      noDatasetAvailable:
        "No Plant dataset is available for this operation.",
      metricsUnavailable:
        "Current Plant KPI values are incomplete for this operation.",
      refreshPlantData: "Refresh plant data",
      loadingPlantIntelligence: "Loading plant intelligence...",
      unableToLoadTrend: "Unable to load plant history.",
      loadingHistory: "Loading historical data...",
      backToDashboard: "Back to Dashboard",
      performanceHistory: "Plant performance history",
      trendRange: "Plant trend range",
      thirtyDaySummary: "30-Day Summary",
      ninetyDaySummary: "90-Day Summary",
      oneYearSummary: "1-Year Summary",
      threeYearSummary: "3-Year Summary",
      fiveYearSummary: "5-Year Summary",
      chartActualAgainstTarget90:
        "actual performance against target, last 90 days",
      chartActualAgainstTarget1Y:
        "weekly actual performance against target, last year",
      chartActualAgainstTarget3Y:
        "monthly actual performance against target, last 3 years",
      chartActualAgainstTarget5Y:
        "monthly actual performance against target, last 5 years",
      days: "days",
      day: "day",
      weeks: "weeks",
      week: "week",
      months: "months",
      month: "month",
      daysAtOrAboveTarget: "Days at or above target",
      weeksAtOrAboveTarget: "Weeks at or above target",
      monthsAtOrAboveTarget: "Months at or above target",
      daysBelowTarget: "Days below target",
      weeksBelowTarget: "Weeks below target",
      monthsBelowTarget: "Months below target",
      averageAttainment: "Average attainment",
      lastSevenDayTrend: "Last 7-day trend",
      lastFourWeekTrend: "Last 4-week trend",
      lastThreeMonthTrend: "Last 3-month trend",
      comparedPreviousSevenDays: "Compared with the previous 7 days",
      comparedPreviousFourWeeks: "Compared with the previous 4 weeks",
      comparedPreviousThreeMonths: "Compared with the previous 3 months",
      declining: "Declining",
      stable: "Stable",
      aiConfidence: "AI Confidence",
      aiConfidenceHigh: "High",
      aiConfidenceModerate: "Moderate",
      aiConfidenceSupporting: "Based on available Plant data",
      aiExecutiveInsight: "AI Executive Insight",
      aiInsightDescription:
        "Management-level interpretation based on available Plant data.",
      priorityLabel: "Priority",
      aiPriority: {
        high: "High",
        medium: "Medium",
        normal: "Normal",
      },
      whatsHappening: "WHAT'S HAPPENING?",
      whyItMatters: "WHY DOES IT MATTER?",
      likelyContributors: "LIKELY CONTRIBUTORS",
      managementPriority: "MANAGEMENT PRIORITY",
      recommendedManagementPriority: "RECOMMENDED MANAGEMENT PRIORITY",
      aiHappeningBelow: "Plant performance is below target at",
      aiHappeningOnTarget: "Plant performance is at or above target at",
      aiWhyBelow:
        "Sustained Plant performance below target can constrain processing volume, metal output, and unit-cost performance.",
      aiWhyOnTarget:
        "Maintaining stable Plant performance protects processing delivery, metal output, and operating-cost performance.",
      aiContributorThroughput: "Throughput gap versus target",
      aiContributorRecovery: "Recovery gap versus target",
      aiContributorConstraints: "Plant availability / process constraints",
      aiVerify: "Verify",
      aiManagementPriorityRecovery:
        "Stabilize the underperforming Plant KPI, verify the operating constraint, and assign a recovery action with an owner and due date.",
      aiManagementPriorityMaintain:
        "Maintain current operating conditions and monitor throughput and recovery for early signs of deterioration.",
      aiEvidenceNote:
        "Availability, downtime, and process causes require confirmation from the relevant operational data.",
      aiRecommendedActions: "AI Recommended Actions",
      aiActionsDescription:
        "Convert management attention into executable Plant follow-up.",
      actionsCountLabel: "actions",
      actionThroughputTitle: "Investigate Plant throughput loss",
      actionThroughputText:
        "Review periods with the largest throughput losses and confirm the operating cause against plan.",
      actionRecoveryTitle: "Review Plant recovery drivers",
      actionRecoveryText:
        "Review recovery performance, process stability, and available operating indicators for the underperforming periods.",
      actionConstraintsTitle: "Verify Plant operating constraints",
      actionConstraintsText:
        "Confirm Plant availability, downtime, and process constraints, then assign the required follow-up.",
      actionStabilityTitle: "Preserve stable Plant conditions",
      actionStabilityText:
        "Confirm the operating conditions supporting target performance and continue monitoring them.",
      priorityHigh: "High",
      priorityMedium: "Medium",
      priorityNormal: "Normal",
      createAction: "Create Action",
      viewAction: "View Action",
      actionCreateError: "Unable to create executive action.",
      actionStatusOpen: "Open",
      actionStatusInProgress: "In Progress",
      actionStatusCompleted: "Completed",
      actionStatusBlocked: "Blocked",
      relatedExecutiveActions: "Related Executive Actions",
      relatedActionsDescription:
        "Track management actions created from Plant recommendations.",
      openActionCenter: "Open Action Center",
      loadingRelatedActions: "Loading related executive actions...",
      relatedActionsLoadError: "Unable to load related executive actions.",
      notStarted: "Not started",
      beingExecuted: "Being executed",
      successfullyClosed: "Successfully closed",
      requiresIntervention: "Requires intervention",
      completion: "Completion",
      overallCompletion: "Overall completion",
      executiveActionCompletion: "Executive Action Completion",
      actionsCompleted: "actions completed",

      plantKpi:
        "Plant KPI",

      target:
        "Target",

      healthy:
        "Healthy",

      attentionRequired:
        "Attention Required",

      critical:
        "Critical",

      plantOperatingStatus:
        "Plant Operating Status",

      combinedPerformanceDescription:
        "Combined throughput and recovery performance.",

      throughputPerformance:
        "Throughput Performance",

      recovery:
        "Recovery",

      plantPerformance:
        "Plant Performance",

      actual:
        "Actual",

      variance:
        "Variance",

      atOrAboveTarget:
        "At / Above Target",

      belowTarget:
        "Below Target",

      actualAtOrAboveTarget:
        "Actual ≥ Target",

      actualBelowTarget:
        "Actual < Target",

      plantPerformanceTrend:
        "Plant Performance Trend",

      chartActualAgainstTarget:
        "actual performance against target, last 30 days",

      throughput:
        "Throughput",

      throughputPlan:
        "Throughput Plan",

      throughputActual:
        "Throughput Actual",

      attainment: "Attainment",
      belowPlan: "Below Plan",
      performanceSummary: "Performance Summary",
      overallPerformance: "Overall Performance",
      focusAreas: "Focus Areas",
      throughputGap: "Throughput Gap",
      recoveryGap: "Recovery Gap",
      monitoredAreas: "Monitored Areas",
      recentPerformance: "Recent Performance",
      improving: "Improving",
      periodAverage: "Period Average",
      plantTarget: "Plant Target",
      areasOnTarget: "Areas on Target",
      plantPerformanceStatus: "Plant Performance Status",
      performanceBelowTarget: "Performance below target",
      performanceOnTarget: "Performance on target",
      throughputKpi: "Throughput KPI",
      recoveryKpi: "Recovery KPI",
      vsTarget: "vs target",
      noCriticalFocusAreas: "No critical focus areas",
      operatingWithinTargetRange: "Operating within target range",
      lastUpdated: "Last updated",
      operationFallback: "Configured Processing Operation",
      dataSource: "Data: Plant performance",
      timezone: "Timezone",
    },
 
    safety: {
      title: "Safety",
      incidents: "Incidents",
      nearMisses: "Near Misses",
      criticalRisks: "Critical Risks",
      safetyScore: "Safety Score",

      operationalIntelligence: "Operational Intelligence",
      safetyPerformance: "Safety Performance",
      pageDescription:
        "Safety score, incidents, near misses, and critical risk performance.",
      reportingDate: "Reporting Date",
      unavailable: "Unavailable",
      refreshSafetyData: "Refresh safety data",
      unableToLoad: "Unable to load safety analytics.",
      unableToLoadTrend: "Unable to load Safety history.",
      loadingHistory: "Loading Safety history...",
      noDatasetAvailable:
        "No Safety dataset is available for this operation.",
      metricsUnavailable:
        "Current Safety KPI values are incomplete for this operation.",
      trendRange: "Safety trend range",
      thirtyDaySummary: "30-Day Safety Summary",
      ninetyDaySummary: "90-Day Safety Summary",
      oneYearSummary: "1-Year Safety Summary",
      threeYearSummary: "3-Year Safety Summary",
      fiveYearSummary: "5-Year Safety Summary",
      chartActualAgainstTarget30D:
        "daily actual performance against target, last 30 days",
      chartActualAgainstTarget90D:
        "daily actual performance against target, last 90 days",
      chartActualAgainstTarget1Y:
        "weekly actual performance against target, last year",
      chartActualAgainstTarget3Y:
        "monthly actual performance against target, last 3 years",
      chartActualAgainstTarget5Y:
        "monthly actual performance against target, last 5 years",
      recentPeriodTrend: "Recent {count}-Period Trend",
      previousPeriodComparison:
        "Safety score compared with the previous {count} periods.",
      pointsValue: "{value} pts",
      periodValue: "{count} periods ({percent}%)",
      periodValueSingular: "{count} period ({percent}%)",
      rangeSection: "Range",
      lastSevenDayTrend: "Last 7-Day Trend",
      lastFourWeekTrend: "Last 4-Week Trend",
      lastThreeMonthTrend: "Last 3-Month Trend",
      previousSevenDaysComparison: "Compared with the previous 7 days.",
      previousFourWeeksComparison: "Compared with the previous 4 weeks.",
      previousThreeMonthsComparison: "Compared with the previous 3 months.",
      backToDashboard: "Back to Dashboard",
      aiExecutiveInsight: "AI Executive Insight",
      aiInsightDescription:
        "Rule-based executive interpretation of current Safety performance.",
      priorityLabel: "Priority",
      whatsHappening: "What's Happening?",
      whyItMatters: "Why Does It Matter?",
      likelyContributors: "Likely Contributors",
      managementPriority: "Management Priority",
      recommendedManagementPriority: "Recommended Management Priority",
      aiRecommendedActions: "AI Recommended Actions",
      aiActionsDescription:
        "Practical actions derived from the current Safety indicators.",
      actionsCountLabel: "actions",
      noCurrentSafetyExceptions: "No current Safety exceptions identified",
      aiWhyCriticalRisk:
        "An open critical risk requires immediate ownership and verified control effectiveness.",
      aiWhyIncident:
        "A recordable incident requires management review and confirmation of corrective actions.",
      aiWhyBelowTarget:
        "A below-target Safety Score indicates weakening control performance that should be monitored.",
      aiWhyControlled:
        "Current indicators show controlled performance; continued verification protects this position.",
      createAction: "Create Action",
      viewAction: "View Action",
      actionCreateError: "Unable to create executive action.",
      actionStatusOpen: "Open",
      actionStatusInProgress: "In Progress",
      actionStatusCompleted: "Completed",
      actionStatusBlocked: "Blocked",
      relatedExecutiveActions: "Related Executive Actions",
      relatedActionsDescription:
        "Persisted Safety actions and their current execution status.",
      openActionCenter: "Open Action Center",
      loadingRelatedActions: "Loading related executive actions...",
      relatedActionsLoadError: "Unable to load related Safety actions.",
      retry: "Retry",
      notStarted: "Not started",
      beingExecuted: "Being executed",
      successfullyClosed: "Successfully closed",
      requiresIntervention: "Requires intervention",
      completion: "Completion",
      overallCompletion: "Overall completion",
      executiveActionCompletion: "Executive Action Completion",
      actionsCompleted: "actions completed",

      safetyOperatingStatus: "Safety Operating Status",
      attentionRequired: "Attention Required",
      controlled: "Controlled",
      monitor: "Monitor",
      statusDescriptionAttention:
        "A recordable incident or critical risk requires management attention.",
      statusDescriptionControlled:
        "Safety performance is controlled with no current recordable incidents or critical risks.",
      statusDescriptionMonitor:
        "No current incidents or critical risks, but the Safety Score is below target.",

      atOrAboveTarget: "At / above target",
      atOrAboveTargetCompact: "≥ Target",
      belowTargetCompact: "< Target",
      targetValue: "Target {value}%",
      noRecordableIncidents: "No recordable incidents",
      managementAttentionRequired: "Management attention required",
      noNearMissesReported: "No near misses reported",
      reviewAndLearn: "Review and learn",
      noOpenCriticalRisks: "No open critical risks",
      immediateAttentionRequired: "Immediate attention required",

      recordableIncidents: "Recordable Incidents",
      safetyPerformanceTrend: "Safety Performance Trend",
      chartActualAgainstTarget:
        "actual performance against target, last 30 days",
      score: "Score",
      target: "Target",
      actual: "Actual",
      variance: "Variance",
      atTarget: "At Target",
      aboveTarget: "Above Target",
      actualAtOrAboveTarget: "Actual ≥ Target",
      actualBelowTarget: "Actual < Target",
      noIncidents: "No Incidents",
      incidentRecorded: "Incident Recorded",
      noNearMisses: "No Near Misses",
      noCriticalRisks: "No Critical Risks",
      criticalRiskPresent: "Critical Risk Present",

      loadingPerformance: "Loading safety performance...",
      managementReviewRequired: "Management review required",
      periodsAtOrAboveTarget: "Periods at / above target",
      periodsBelowTarget: "Periods below target",
      periodsCount: "{count} periods",
      averageSafetyScore: "Average safety score",
      highestScore: "Highest score",
      lowestScore: "Lowest score",
      improving: "Improving",
      declining: "Declining",
      reviewCriticalRisk: "Review outstanding critical risk",
      reviewCriticalRiskDescription:
        "Confirm responsible owner, mitigation controls and agreed closure date.",
      investigateNearMiss: "Investigate near-miss pattern",
      investigateNearMissDescription:
        "Review recent near-miss events and identify recurring causes or control weaknesses.",
      verifyCriticalControls: "Verify critical controls",
      verifyCriticalControlsDescription:
        "Confirm critical safety controls remain effective and evidence is current.",
      highPriority: "High Priority",
      mediumPriority: "Medium Priority",
      verification: "Verification",
      currentPeriod: "Current Period",
      chartLastThirtyPeriods:
        "actual performance against target, last 30 periods",
      belowTarget: "Below target",
      noTrendData: "No safety trend data available.",
    },
 
    reports: {
      title: "Executive Reports",
      headerDescription: "Generate executive-ready reports, operational reviews, board presentations, and structured data exports for mine leadership meetings.",
      pdfReports: "PDF Reports",
      powerPointBoardPack: "PowerPoint Board Pack",
      excelExport: "Excel Export",
      availableOutputs: "Available outputs",
      availableOutputsDescription: "Daily, weekly, monthly, PowerPoint, and Excel.",
      executiveBoardPack: "Executive Board Pack",
      executiveBoardPackSubtitle: "Board-ready PowerPoint presentation for executive operational reviews.",
      onDemand: "On demand",
      newLabel: "NEW",
      dailyExecutiveReport: "Daily Executive Report",
      dailyExecutiveReportSubtitle: "Meeting-ready daily summary for mine leadership.",
      weeklyOperationsReport: "Weekly Operations Report",
      weeklyOperationsReportSubtitle: "Operational trend review for weekly performance meetings.",
      monthlyKpiPack: "Monthly KPI Pack",
      monthlyKpiPackSubtitle: "Executive KPI pack for monthly leadership review.",
      daily: "Daily",
      weekly: "Weekly",
      monthly: "Monthly",
      includes: "Includes",
      executiveKpiSummary: "Executive KPI Summary",
      productionTrend: "Production Trend",
      fleetPlantSafety: "Fleet, Plant & Safety",
      keyOperationalRisks: "Key Operational Risks",
      managementActions: "Management Actions",
      executiveRecommendations: "Executive Recommendations",
      executiveSummary: "Executive Summary",
      productionPerformance: "Production Performance",
      fleetPlantStatus: "Fleet & Plant Status",
      safetyRiskOverview: "Safety & Risk Overview",
      priorityActions: "Priority Actions",
      weeklyKpiTrends: "Weekly KPI Trends",
      departmentPerformance: "Department Performance",
      riskMovement: "Risk Movement",
      aiRecommendations: "AI Recommendations",
      actionFollowUp: "Action Follow-up",
      mineHealthScore: "Mine Health Score",
      monthlyKpiSummary: "Monthly KPI Summary",
      productionVariance: "Production Variance",
      riskRegister: "Risk Register",
      managementCommentary: "Management Commentary",
      generatePowerPoint: "Generate PowerPoint",
      generatingPowerPoint: "Generating PowerPoint...",
      generatePdf: "Generate PDF",
      generatingPdf: "Generating PDF...",
      exportExcel: "Export Excel",
      generatingExcel: "Generating Excel...",
      excelExportSubtitle: "Export operational datasets for analysis, sharing, and Power BI.",
      summary: "Summary",
      production: "Production",
      fleet: "Fleet",
      plant: "Plant",
      safety: "Safety",
      maintenance: "Maintenance",
      definitions: "Definitions",
      reportHistory: "Report History",
      reportHistoryDescription: "Recent executive reports generated by Mine Manager AI.",
      refreshReportHistory: "Refresh report history",
      loadingReportHistory: "Loading report history...",
      noReportHistory: "No report history yet",
      noReportHistoryDescription: "Generate a PDF, PowerPoint, or Excel report to create the first history record.",
      report: "Report",
      format: "Format",
      mine: "Mine",
      generated: "Generated",
      size: "Size",
      status: "Status",
      unnamedReport: "Unnamed Report",
      system: "System",
      done: "Done",
      completed: "Completed",
      pending: "Pending",
      failed: "Failed",
      unknown: "Unknown",
      historyLoadError: "Unable to load report history. Please confirm the backend is running.",
      reportGenerateError: "Unable to generate the report. Please confirm the backend is running.",
      sessionExpired: "Your session has expired. Please sign in again.",
      reportTypesCount: "6 REPORT TYPES",
      quarterlyPerformanceReport: "Quarterly Performance Report",
      annualPerformanceReport: "Annual Performance Report",
      generateReportHeading: "GENERATE REPORT",
      generateReportDescription: "Select an executive report type and reporting period.",
      quarterlyDescription: "Quarterly operating performance and outlook",
      quarterlyFrequency: "Quarterly",
      quarterlyKpiPerformance: "Quarterly KPI Performance",
      trendVariance: "Trend & Variance",
      riskOutlook: "Risk & Outlook",
      annualDescription: "Annual operating performance and executive review",
      annualFrequency: "Annually",
      annualKpiPerformance: "Annual KPI Performance",
      yearOverYearTrend: "Year-over-Year Trend",
      executiveReview: "Executive Review",
      comingSoon: "Coming soon",
      executiveIntelligence: "EXECUTIVE INTELLIGENCE",
      reportingCenter: "REPORTING CENTER",
      reportingDate: "REPORTING DATE",
      refreshExecutiveReports: "Refresh executive reports",
      reportsLabel: "REPORTS",
      noReportPermission: "You do not have permission to download this report.",
      reportServiceError: "The report service encountered an error. Please review the backend logs.",
      powerPointSuccess: "Executive PowerPoint Board Pack generated successfully.",
      dailySuccess: "Daily Executive Report generated successfully.",
      weeklySuccess: "Weekly Operations Report generated successfully.",
      monthlySuccess: "Monthly KPI Pack generated successfully.",
      excelSuccess: "Executive Excel workbook exported successfully.",
      excel: "Executive Excel Export",
      powerpoint: "Executive PowerPoint Board Pack",
      history: "Report History",
    },
 
    userManagement: {
      title: "User Management", subtitle: "Manage company users, access roles, and account status.", newUser: "New User",
      totalUsers: "Total Users", activeUsers: "Active Users", inactiveUsers: "Inactive Users", companyUsers: "Company Users",
      companyUsersDescription: "Users assigned to your current company account.", loading: "Loading users...", emptyTitle: "No users found",
      emptyDescription: "Create the first company user to begin managing access.", createUser: "Create User", name: "Name", email: "Email",
      role: "Role", status: "Status", created: "Created", actions: "Actions", userId: "User ID", active: "Active", inactive: "Inactive",
      manageUser: "Manage {name}", editUser: "Edit User", resetPassword: "Reset Password", deactivateUser: "Deactivate User",
      activateUser: "Activate User", createNewUser: "Create New User", createDescription: "Add a user to the current company account.",
      closeCreateDialog: "Close create user dialog", fullName: "Full Name", emailAddress: "Email Address", temporaryPassword: "Temporary Password",
      minimumCharacters: "Minimum 8 characters.", hidePassword: "Hide password", showPassword: "Show password",
      administrator: "Administrator", generalManager: "General Manager", mineManager: "Mine Manager", superintendent: "Superintendent", fuelAttendant: "Fuel Attendant", dispatcher: "Dispatcher", loadChecker: "Load Checker", viewer: "Viewer",
      createInfo: "The new account will be active immediately. The user can sign in using the email address and temporary password entered above.",
      creating: "Creating...", editDescription: "Update the user profile and access role.", closeEditDialog: "Close edit user dialog",
      editInfo: "Updating this user changes their profile and assigned role. It does not change their password or active status.",
      saving: "Saving...", saveChanges: "Save Changes", statusDescription: "Confirm the account status change.",
      deactivateConfirm: "Deactivate {name}? This user will no longer be able to sign in.", activateConfirm: "Activate {name}? This user will be able to sign in again.",
      administratorWarning: "Administrator accounts should only be deactivated when another active administrator can manage the company.",
      updating: "Updating...", deactivate: "Deactivate", activate: "Activate", resetDescription: "Set a new temporary password for this user.",
      closeResetDialog: "Close reset password dialog", shareSecurely: "Share the temporary password securely.", newTemporaryPassword: "New Temporary Password",
      hideNewPassword: "Hide new password", showNewPassword: "Show new password", confirmNewPassword: "Confirm New Password",
      hideConfirmedPassword: "Hide confirmed password", showConfirmedPassword: "Show confirmed password",
      sessionWarning: "Existing sessions may remain active until their authentication tokens expire. The new password is required for the user's next login.",
      resetting: "Resetting...", fullNameRequired: "Full name is required.", fullNameMinimum: "Full name must contain at least 2 characters.",
      emailRequired: "Email address is required.", emailInvalid: "Enter a valid email address.", roleRequired: "Role is required.",
      passwordRequired: "Password is required.", passwordMinimum: "Password must contain at least 8 characters.", newPasswordRequired: "New password is required.",
      passwordMaximum: "Password must not exceed 128 characters.", confirmPasswordRequired: "Confirm the new password.", passwordsMismatch: "Passwords do not match.",
      loadError: "Unable to load users.", createdSuccess: "{name} was created successfully.", createError: "Unable to create the user.",
      invalidSelection: "A valid user was not selected.", updatedSuccess: "{name} was updated successfully.", updateError: "Unable to update the user.",
      activatedSuccess: "{name} was activated successfully.", deactivatedSuccess: "{name} was deactivated successfully.", statusError: "Unable to update the user status.",
      passwordResetSuccess: "{name}'s password was reset successfully.", passwordResetError: "Unable to reset the password.",
    },

    auditTrail: {
      title: "Audit Trail", subtitle: "Review security and administrative activity across your company.", loadError: "Unable to load audit activity.",
      totalLogs: "Total Logs", successful: "Successful", failed: "Failed", todayActivity: "Today's Activity", activityRecords: "Activity Records",
      recordCount: "{count} record", recordsCount: "{count} records", recordsAria: "Audit activity records", dateTime: "Date & Time", actor: "Actor",
      action: "Action", entity: "Entity", description: "Description", status: "Status", loading: "Loading audit activity...",
      emptyTitle: "No audit activity found", emptyDescription: "Try adjusting the filters or date range.", system: "System",
      createUser: "Create User", updateUser: "Update User", activateUser: "Activate User", deactivateUser: "Deactivate User", resetPassword: "Reset Password",
      success: "Success", user: "User", allActions: "All actions", allEntities: "All entities", allStatuses: "All statuses",
      searchLabel: "Search", searchPlaceholder: "Search descriptions", actorEmail: "Actor email", startDate: "Start date", endDate: "End date", clearFilters: "Clear filters",
    },

    systemHealth: {
      title: "System Health", subtitle: "Mine Manager AI Platform Monitoring", checkingServices: "Checking Mine Manager AI services...", loadError: "Unable to load system health.",
      live: "Live", paused: "Paused", updatedAt: "Updated {time}", waitingFirstCheck: "Waiting for first check", nextRefresh: "Next refresh",
      autoRefresh: "Auto Refresh", refreshing: "Refreshing...", systemOverview: "System Overview",
      overviewDescription: "Current service health and performance indicators.", healthyServices: "Healthy Services", warnings: "Warnings",
      servicesMonitored: "{count} services monitored", oneServiceAttention: "1 service needs attention", servicesAttention: "{count} services need attention",
      averageCheck: "Average Check", averageCheckDescription: "Average service-check duration", slowestService: "Slowest Service", platformStatus: "Platform Status",
      lastRealCheck: "Last Real Check", responseSource: "Response Source", cacheAge: "Cache Age", cacheTtl: "Cache TTL", environment: "Environment",
      version: "Version", services: "Services", checkDuration: "Check Duration", apiResponseTime: "API Response Time", checkPerformance: "Check Performance",
      operationsSummary: "System health operations summary", monitoring: "Monitoring", critical: "Critical", slowestDuration: "Slowest Duration",
      cachedResult: "Cached result", liveSystemCheck: "Live system check", cached: "Cached", liveCheck: "Live Check",
      performanceStatus: "{status} Performance", performanceOutsideThreshold: "Service performance is outside the preferred threshold.",
      service: "Service", noStatusInformation: "No status information available", latency: "Latency", provider: "Provider", freeSpace: "Free space",
      usedSpace: "Used space", totalSpace: "Total space", freeSpacePercent: "Free space %", tablesLoaded: "Tables loaded",
      noPerformanceStatus: "No performance status", noActiveWarnings: "No active warnings", healthCheck: "Health check",
      performanceTimeline: "Performance Timeline", performanceTimelineDescription: "Response-time trend from the latest 30 health checks.",
      checksCount: "{count} / 30 checks", overallCheck: "Overall Check", databaseLatency: "Database Latency", demoDataCheck: "Demo Data Check", demoData: "Demo Data",
      noPerformanceHistory: "No performance history yet", noPerformanceHistoryDescription: "Health-check history will appear after the first successful request and will continue building during automatic and manual refreshes.",
      unknownTime: "Unknown time", healthEvent: "System Health event", noIncidentInformation: "No additional incident information is available.",
      incidentTimeline: "Incident Timeline", incidentTimelineDescription: "Recent service status changes and recoveries.", eventsCount: "{count} events",
      showingEvents: "Showing the latest {visible} of {total} events.", clearIncidentHistory: "Clear incident history", noIncidents: "No incidents recorded",
      noIncidentsDescription: "Service warnings, critical changes, and recoveries will appear here as monitoring updates are received.",
      serviceAttention: "Service requires attention.", currentLatency: "{message} Current latency: {latency} ms.", enteredState: "{service} entered {status} state",
      serviceRecovered: "{service} recovered", returnedHealthy: "Service returned to healthy status.",
      incident_warning: "Warning", incident_unhealthy: "Critical", incident_recovered: "Recovered", incident_healthy: "Healthy", incident_info: "Info",
      status_healthy: "Healthy", status_warning: "Warning", status_unhealthy: "Unhealthy", status_unknown: "Unknown",
    },

    supportDiagnostics: {
      title: "Support Diagnostics", subtitle: "Review runtime, database, storage, logs, health, and deployment-readiness information.",
      loading: "Loading support diagnostics...", loadError: "Unable to load support diagnostics.", download: "Download Diagnostics", downloaded: "Diagnostics downloaded: {filename}",
      downloadError: "Unable to download support diagnostics.", securityNotice: "Sensitive credentials are excluded from this diagnostics report.",
      overallStatus: "Overall Status", database: "Database", storage: "Storage", runtimeDirectories: "Runtime Directories",
      applicationInformation: "Application Information", runtimeEnvironment: "Current runtime and environment", application: "Application", version: "Version",
      environment: "Environment", debugEnabled: "Debug enabled", serverTime: "Server time", operatingSystem: "Operating system", processId: "Process ID",
      databaseUser: "Database user", serverVersion: "Server version", alembicRevision: "Alembic revision", responseTime: "Response time", sslExpected: "SSL expected",
      diskStorage: "Disk Storage", path: "Path", total: "Total", used: "Used", free: "Free", freeUnit: "free", systemHealth: "System Health",
      checkedAt: "Checked at", cached: "Cached", cacheAge: "Cache age", slowestService: "Slowest service", deploymentReadiness: "Deployment Readiness",
      readinessScore: "Readiness score", passed: "Passed", warnings: "Warnings", failed: "Failed", applicationLogs: "Application Logs",
      logDirectory: "Log directory", logFiles: "Log files", recentEntries: "Recent entries", filesystemReadiness: "Application file-system readiness",
      dependencies: "Dependencies", packageVersions: "Installed backend package versions", generated: "Generated", duration: "Duration", unknown: "Unknown",
      status_healthy: "Healthy", status_available: "Available", status_warning: "Warning", status_failed: "Failed",
      status_not_configured: "Not Configured", status_not_available: "Not Available",
    },

    securityConfiguration: {
      title: "Security Configuration Center", eyebrow: "Security & Enterprise Readiness",
      subtitle: "Review deployment readiness, security controls, system dependencies, and production configuration.",
      checking: "Checking deployment readiness", checkingDescription: "Reviewing security, database, filesystem, dependencies, and operational configuration.",
      unavailable: "Readiness check unavailable", tryAgain: "Try Again", loadError: "Unable to load the deployment readiness report.",
      refreshing: "Refreshing...", refreshChecks: "Refresh Checks", deploymentStatus: "Deployment status", unknown: "Unknown", ready: "Ready",
      lastChecked: "Last checked", passed: "Passed", warnings: "Warnings", failed: "Failed", immediateAttention: "Immediate attention",
      blockingIssues: "Blocking Issues", systemValidation: "System validation", readinessChecks: "Readiness Checks", checks: "checks",
      category_application: "Application", category_security: "Security", category_database: "Database", category_filesystem: "Filesystem",
      category_dependencies: "Dependencies", category_operations: "Operations", optional: "Optional", recommendedAction: "Recommended action",
      configurationActions: "Configuration actions", recommendedActions: "Recommended Actions", noRecommendations: "No outstanding recommendations",
      noRecommendationsDescription: "The current deployment configuration passed all recommended readiness checks.",
      deploymentEnvironment: "Deployment environment", runtimeInformation: "Runtime Information", environment: "Environment",
      operatingSystem: "Operating system", architecture: "Architecture", status_pass: "Passed", status_warning: "Warning", status_fail: "Failed",
      status_ready: "Ready", status_not_ready: "Not Ready", status_pilot_ready: "Pilot Ready", status_production_ready: "Production Ready", status_unknown: "Unknown",
    },

    settings: {
      title: "Settings",
      company: "Company",
      mine: "Mine",
      language: "Language",
      timezone: "Timezone",
      configuration: "Configuration",
      configurationCenter: "Configuration Center",
      pageDescription:
        "Configure branding, mine setup, KPI targets, shifts, and alert thresholds.",
      organization: "Organization",
      configured: "Configured",
      active: "Active",
      inactive: "Inactive",
      live: "Live",
      theme: "Theme",
      alerts: "Alerts",
      shifts: "Shifts",
      kpiTargets: "KPI Targets",
      alertThresholds: "Alert Thresholds",
      siteLocation: "Site location",
      whiteLabelColor: "White label color",
      warningCriticalLimits: "Warning and critical limits",
      configuredCount: "{count} configured",
      saveSuccess: "Configuration saved successfully.",
      saveError: "Unable to save configuration.",
      companyInformation: "Company Information",
      companyDescription:
        "Configure organization identity, logo, language, and timezone.",
      companyName: "Company Name",
      companyLogo: "Company Logo",
      uploadLogo: "Upload Logo",
      companyLogoPreview: "Company logo preview",
      currentLogo: "Current Logo",
      newLogoSelected: "New logo selected",
      mineInformation: "Mine Information",
      mineDescription: "Configure mine-specific operating details.",
      mineName: "Mine Name",
      siteCode: "Site Code",
      location: "Location",
      mineType: "Mine Type",
      shiftPattern: "Shift Pattern",
      operatingHours: "Operating Hours",
      calendarType: "Calendar Type",
      themeWhiteLabel: "Theme & White Label",
      themeDescription:
        "Select a ready-made theme or fine-tune brand colors visually.",
      themePresets: "Theme Presets",
      greenTheme: "Green Theme",
      blueTheme: "Blue Theme",
      orangeTheme: "Orange Theme",
      purpleTheme: "Purple Theme",
      darkTheme: "Dark Theme",
      primaryColor: "Primary Color",
      secondaryColor: "Secondary Color",
      shiftConfiguration: "Shift Configuration",
      shiftConfigurationDescription:
        "Manage shift names, start times, end times, and active status.",
      shift: "Shift",
      shiftName: "Shift Name",
      startTime: "Start Time",
      endTime: "End Time",
      shiftType: "Shift Type",
      activeShift: "Active Shift",
      kpiTargetManagement: "KPI Target Management",
      kpiTargetDescription:
        "Configure operational KPI targets, warning thresholds, and critical thresholds.",
      kpiName: "KPI Name",
      category: "Category",
      targetValue: "Target Value",
      unit: "Unit",
      warningThreshold: "Warning Threshold",
      criticalThreshold: "Critical Threshold",
      direction: "Direction",
      alertThresholdManagement: "Alert Threshold Management",
      alertThresholdDescription:
        "Configure warning and critical limits used by the risk engine.",
      alert: "Alert",
      alertName: "Alert Name",
      warningValue: "Warning Value",
      criticalValue: "Critical Value",
      alertLevel: "Alert Level",
      reset: "Reset",
      saving: "Saving...",
      saveChanges: "Save Changes",
      liveConfigurationPreview: "Live Configuration Preview",
      logoPreview: "Logo preview",
      brandPreviewLogo: "Brand preview logo",
      previewDescription: "This is how users will see your product",
      primaryAction: "Primary Action",
      activeNavigationHighlight: "Active navigation / KPI highlight",
      companyNameFallback: "Company Name",
      mineNameFallback: "Mine Name",
      englishDisplayName: "English Display Name",
      mongolianDisplayName: "Mongolian Display Name",
      companyEnglishDisplayHelp:
        "Used in English dashboards and reports. Leave blank to use the default company name.",
      companyMongolianDisplayHelp:
        "Used in Mongolian dashboards and reports. Leave blank to use the default company name.",
      mineEnglishDisplayHelp:
        "Used as the English mine/operation display name. Leave blank to use the default name.",
      mineMongolianDisplayHelp:
        "Used as the Mongolian mine/operation display name. Leave blank to use the default name.",
    },
  },
 
  MN: {
    coal: {
      commodity: "Нүүрс", mineName: "Нүүрсний ил уурхайн үйл ажиллагаа",
      romProduction: "ROM нүүрсний олборлолт", productCoal: "Бүтээгдэхүүн нүүрс",
      wasteMovement: "Хөрс хуулалт", strippingRatio: "Хөрс хуулалтын коэффициент",
      coalRecovery: "Нүүрс авалт", quality: "Нүүрсний чанар", ash: "Үнслэг",
      moisture: "Чийглэг", calorificValue: "Илчлэг",
      chpp: "Нүүрс баяжуулах / боловсруулах үйлдвэр",
      fleetAvailability: "Техникийн бэлэн байдал",
      plantAvailability: "Нүүрс боловсруулах үйлдвэрийн бэлэн байдал",
      loadExecutiveDemo: "Удирдлагын демо ачаалах",
      specificationCompliance: "Бүтээгдэхүүний стандартын нийцэл",
    },
    common: {
      appName: "Mine Manager AI",
      loading: "Уншиж байна...",
      preparing: "Бэлтгэж байна...",
      save: "Хадгалах",
      cancel: "Цуцлах",
      close: "Хаах",
      refresh: "Шинэчлэх",
      export: "Экспорт",
      download: "Татах",
      status: "Төлөв",
      date: "Огноо",
      mine: "Уурхай",
      language: "Хэл",
      english: "English",
      mongolian: "Монгол",
      yes: "Тийм",
      no: "Үгүй",
      none: "Байхгүй",
      notAvailable: "Мэдээлэл байхгүй",
      noData: "Өгөгдөл байхгүй",
      current: "Одоогийн",
      target: "Зорилт",
      actual: "Гүйцэтгэл",
      plan: "Төлөвлөгөө",
      variance: "Зөрүү",
      trend: "Чиг хандлага",
      forecast: "Таамаг",
      drivers: "Нөлөөлөгч хүчин зүйлс",
      recommendations: "Зөвлөмж",
      details: "Дэлгэрэнгүй",
      viewDetails: "Дэлгэрэнгүй харах",
      updated: "Шинэчилсэн",
      critical: "Ноцтой",
      high: "Өндөр",
      medium: "Дунд",
      low: "Бага",
      normal: "Хэвийн",
      good: "Сайн",
      warning: "Анхаарах",
      healthy: "Хэвийн сайн",
      improving: "Сайжирч байна",
      stable: "Тогтвортой",
      declining: "Буурч байна",
      unknown: "Тодорхойгүй",
    },

    login: {
      logoAlt: "Mine Manager AI лого",
      brandSubtitle: "Удирдлагын үйл ажиллагааны мэдээллийн платформ",
      commercialMvp: "Арилжааны MVP · Хувилбар 1.0",
      heroTitle:
        "Үйл ажиллагааны өгөгдлийг удирдлагын шийдвэр болгон хувиргана.",
      heroTagline: "Хяна. Шинжил. Үйлд.",
      brandSupport:
        "Орчин үеийн уул уурхайн компаниудад зориулсан аюулгүй, AI-д суурилсан үйл ажиллагааны мэдээллийн шийдэл.",
      brandFooter:
        "Аюулгүй туршилтын нэвтрэлт · Уурхайн удирдлагад зориулсан",
      welcomeBack: "Тавтай морилно уу",
      dashboardAccess: "Удирдлагын самбарт нэвтрэх",
      emailAddress: "Имэйл хаяг",
      password: "Нууц үг",
      passwordPlaceholder: "Нууц үгээ оруулна уу",
      rememberMe: "Намайг санах",
      forgotPassword: "Нууц үгээ мартсан уу?",
      signIn: "Нэвтрэх",
      signingIn: "Нэвтэрч байна...",
      unableToSignIn: "Нэвтрэх боломжгүй байна",
      invalidCredentials: "Имэйл хаяг эсвэл нууц үг буруу байна",
      networkError: "Сүлжээний холболт амжилтгүй боллоо",
      secureAccess: "Аюулгүй нэвтрэлт",
      securityDescription:
        "JWT баталгаажуулалт · Үүрэгт суурилсан хандалтын хяналт",
    },
 
    navigation: {
      dashboard: "Хяналтын самбар",
      uploadReports: "Тайлан оруулах",
      production: "Олборлолт",
      fleet: "Техник",
      plant: "Баяжуулах үйлдвэр",
      safety: "Аюулгүй ажиллагаа",
      executiveActions: "Удирдлагын арга хэмжээ",
      executiveReports: "Удирдлагын тайлан",
      reports: "Тайлан",
      userManagement: "Хэрэглэгчийн удирдлага",
      auditTrail: "Үйлдлийн бүртгэл",
      systemHealth: "Системийн төлөв",
      security: "Аюулгүй байдал",
      settings: "Тохиргоо",
      supportDiagnostics: "Системийн оношилгоо",
      logout: "Гарах",
    },
 
    dashboard: {
      title: "Уурхайн удирдлагын төв",
      mineHealth: "Уурхайн ерөнхий төлөв",
      priorityActions: "Нэн тэргүүний ажлууд",
      aiDailyBriefing: "AI өдрийн товч тойм",
      executiveInsights: "AI удирдлагын дүгнэлт",
      predictiveIntelligence: "Урьдчилсан төлөв",
      operationalPerformance: "Үйл ажиллагааны гүйцэтгэл",
      lastUpdated: "Сүүлд шинэчилсэн",
 
      updatingDashboard: "Хяналтын самбарыг шинэчилж байна...",
      updatingKpis: "KPI болон удирдлагын дүгнэлтийг шинэчилж байна...",
      applyingScenario: "Сценарийг хэрэгжүүлж байна:",
      loadingScenario: "Сценарийг ачаалж байна:",
      updating: "Шинэчилж байна",
      loadingKpi: "KPI шинжилгээг уншиж байна...",
      preparingKpi: "Нөлөөлөгч хүчин зүйл, зөвлөмж, таамгийг бэлтгэж байна...",
      loadingKpiDetails: "KPI дэлгэрэнгүй мэдээллийг уншиж байна...",
      unableToPrepareKpi: "KPI шинжилгээг бэлтгэх боломжгүй байна.",
 
      company: "Компани",
      mine: "Уурхай",
      timezone: "Цагийн бүс",
      language: "Хэл",
      live: "Бодит горим",
      demo: "Демо",
      demoLoaded: "Демо бэлэн",
      active: "Идэвхтэй",
      load: "Ачаалах",
      executive: "Удирдлагын демо",
      reset: "Сэргээх",
      dayShift: "Өдрийн ээлж",
 
      selectScenario: "Демо нөхцөл сонгох",
      highPerformingMine: "Өндөр гүйцэтгэлтэй уурхай",
      fleetBreakdown: "Техникийн эвдрэл",
      plantBottleneck: "Үйлдвэрийн хүчин чадлын хязгаарлалт",
      safetyIncident: "Аюулгүй ажиллагааны тохиолдол",
      weatherDelay: "Цаг агаарын саатал",
      winterOperations: "Өвлийн ажиллагаа",
 
      stable: "Тогтвортой",
      excellent: "Маш сайн",
      highPriority: "Нэн тэргүүний",
      watch: "Анхаарах",
      criticalReview: "Яаралтай анхаарах",
      weatherWatch: "Цаг агаарын анхааруулга",
      winterWatch: "Өвлийн ажиллагааны хяналт",
      high: "Өндөр",
      medium: "Дунд",
      low: "Бага",
 
      overallOperationalHealth: "Уурхайн ерөнхий төлөв",
      mineHealthTrend: "Уурхайн төлөвийн хандлага",
      minorRisks: "Бага эрсдэл илэрсэн",
      attentionRequired: "Анхаарал шаардлагатай",
      versusLastWeek: "өнгөрсөн 7 хоногоос",
      versusYesterday: "өчигдрөөс",
 
      keyPerformanceIndicators: "Гол KPI үзүүлэлтүүд",
      viewAllKpis: "Бүх KPI-г харах",
      orePerformance: "Хүдэр олборлолт",
      wasteMovement: "Хөрс хуулалт",
      fleetPerformance: "Техникийн гүйцэтгэл",
      plantPerformance: "Үйлдвэрийн гүйцэтгэл",
      processKpi: "Процессын KPI",
      safetyIncidents: "Аюулгүй ажиллагааны тохиолдол",
      target: "Зорилт",
      availability: "Бэлэн байдал",
      throughput: "Боловсруулах хүчин чадал",
      score: "Үнэлгээ",
      actionRequired: "Арга хэмжээ авах",
      openKpiAnalysis: "{title} шинжилгээг нээх",
      openOperationalDetails: "{title} үйл ажиллагааны дэлгэрэнгүйг нээх",
      last7Days: "Сүүлийн 7 хоног",
 
      viewAllActions: "Бүх ажлыг харах",
      viewFullBriefing: "Дэлгэрэнгүй харах",
      leadershipFocus: "Удирдлагын гол анхаарал",
      riskHeatMap: "Эрсдэлийн зураглал",
      reviewRisks: "Эрсдэлийг харах",
      riskLow: "Бага эрсдэл",
      riskHigh: "Өндөр эрсдэл",
      riskLowLabel: "Бага",
      riskMediumLabel: "Дунд",
      riskHighLabel: "Өндөр",
      riskExtremeLabel: "Маш өндөр",
      riskProduction: "Үйлдвэрлэл",
      riskEquipment: "Техник",
      riskSafety: "Аюулгүй ажиллагаа",
      riskGeotechnical: "Геотехник",
      riskExternal: "Гадаад эрсдэл",
 
      dayMon: "Да",
      dayTue: "Мягмар",
      dayWed: "Лх",
      dayThu: "Пү",
      dayFri: "Ба",
      daySat: "Бя",
      daySun: "Ня",
 
      dueToday: "Өнөөдөр",
      dueTomorrow: "Маргааш",
      dueJul24: "7-р сарын 24-нд",
      kpiHint: "KPI карт дээр дарж үйл ажиллагааны дэлгэрэнгүй хуудсыг нээнэ үү.",
 
      liveSummaryUnavailable: "Бодит удирдлагын хураангуй боломжгүй",
      liveSummaryUnavailableMessage:
        "Хамгийн сүүлийн бодит KPI хураангуйг ачаалж чадсангүй. Одоогийн хяналтын самбарын мэдээлэл хадгалагдана.",
      retryExecutiveSummary: "Удирдлагын хураангуйг дахин оролдох",
      analyticsUnavailable: "Нэгдсэн аналитик боломжгүй",
      analyticsUnavailableMessage:
        "Чиг хандлагын аналитикийг ачаалж чадсангүй. Үндсэн KPI мэдээлэл хэвийн үргэлжилнэ.",
      retryAnalytics: "Аналитикийг дахин оролдох",
      liveSummaryLoadError:
        "Хамгийн сүүлийн бодит удирдлагын KPI хураангуйг ачаалах боломжгүй байна.",
      sharedAnalyticsLoadError: "Нэгдсэн аналитикийг ачаалах боломжгүй байна.",
 
      executiveDemoLoaded: "Удирдлагын демо ачаалагдлаа",
      scenarioLoadedSuccessfully: "сценари амжилттай ачаалагдлаа.",
      demoLoadFailed: "Демо ачаалж чадсангүй",
      checkBackendAndRetry: "Серверийн холболтыг шалгаад дахин оролдоно уу.",
      restoringLiveView: "Бодит хяналтын самбарыг сэргээж байна...",
      demoReset: "Демо сэргээгдлээ",
      restoredToLiveView: "Хяналтын самбар бодит горимд сэргээгдлээ.",
      resetFailed: "Сэргээж чадсангүй",
 
      scenarioContent: {
        highPerforming: {
          priorityAction:
            "Өндөр гүйцэтгэлийг хадгалахдаа ажилтны ядрал болон техникийн ачааллыг хянах",
          riskMessage:
            "Уурхай үйл ажиллагааны гол чиглэлүүдээр төлөвлөгөөнөөс давж байна. Гол эрсдэл нь ажилтны ядрал болон техникийн элэгдлийг нэмэгдүүлэхгүйгээр гүйцэтгэлийг тогтвортой хадгалах явдал юм.",
        },
        fleetBreakdown: {
          priorityAction:
            "Техникийн сэргэлтийн төлөвлөгөөг хэрэгжүүлж, хамгийн их зогсолттой машинуудын засварыг нэн тэргүүнд гүйцэтгэх",
          riskMessage:
            "Техникийн бэлэн байдал 68.8% хүртэл буурч, ашиглалт 71.1% болсон бөгөөд нэг машинд ногдох эвдрэлийн дундаж хугацаа 9.0 цаг болж нэмэгдсэн. Үйлдвэрлэл болон засварын сэргэлтэд уялдаа холбоотой удирдлагын арга хэмжээ шаардлагатай.",
        },
        plantBottleneck: {
          priorityAction:
            "Бутлуур болон тээрмийн хүчин чадлын хязгаарлалтыг шалгах",
          riskMessage:
            "Үйлдвэрийн боловсруулалт зорилтоос доогуур байна. Процессын хязгаарлалт нь өдрийн үйлдвэрлэлийн гүйцэтгэлд нөлөөлж болзошгүй.",
        },
        safetyIncident: {
          priorityAction:
            "Аюулгүй ажиллагааны тохиолдлын шалгалт болон залруулах арга хэмжээний баталгаажуулалтыг дуусгах",
          riskMessage:
            "Бүртгэгдэх аюулгүй ажиллагааны тохиолдол илэрсэн. Удирдлагын яаралтай хяналт шаардлагатай.",
        },
        weatherDelay: {
          priorityAction:
            "Цаг агаарын сааталд уурхайн төлөвлөгөөг тохируулж, тээврийн замын аюулгүй сэргэлтийг нэн тэргүүнд хэрэгжүүлэх",
          riskMessage:
            "Их бороо тээврийн замын нөхцөлийг муутгаж, техникийн бүтээмжийг бууруулан хөрс хуулалтыг саатуулж байна. Зам засвар, усны менежмент болон аюулгүй ажиллагааны хяналтад төвлөрнө үү.",
        },
        winterOperations: {
          priorityAction:
            "Өвлийн ажиллагааны хэмнэлийг тогтворжуулж, хүйтний нөхцөл дэх техникийн бэлэн байдлыг баталгаажуулах",
          riskMessage:
            "Өвлийн нөхцөл техникийн бүтээмж болон тээвэрлэлтийн үр ашгийг бууруулж байна. Гол эрсдэлүүдэд хүйтэн асаалт, мөстсөн зам, ээлжийн бүтээмж буурах болон засварын ачаалал нэмэгдэх орно.",
        },
        stable: {
          priorityAction: "Одоогийн үйл ажиллагааны сахилга батыг хадгалах",
          riskMessage:
            "Одоогийн демо өгөгдлөөр томоохон үйл ажиллагааны эрсдэл илрээгүй.",
          liveRiskMessage:
            "Одоогийн KPI босго үзүүлэлтээр томоохон үйл ажиллагааны эрсдэл илрээгүй.",
        },
      },
 
      briefings: {
        live:
          "{mineName} уурхайн одоогийн нэгдсэн төлөвийн үнэлгээ {mineHealthScore}. Хүдрийн гүйцэтгэл {orePerformance}%, хөрс хуулалт {wastePerformance}%, техникийн ашиглалт {fleetPerformance}%, үйлдвэрийн гүйцэтгэл {plantPerformance}%, аюулгүй ажиллагааны тохиолдол {safetyIncidents} байна.",
        highPerforming:
          "{scenario}: {mineName} уурхайн үйл ажиллагааны гол чиглэлүүд төлөвлөгөөнөөс давж, нэгдсэн төлөвийн үнэлгээ {mineHealthScore} байна. Хүдэр {oreTrend}, хөрс хуулалт {wasteTrend}-ийн өөрчлөлттэй бөгөөд техникийн гүйцэтгэл сайн хэвээр байна. Удирдлага гүйцэтгэлийн сахилга батыг хадгалахдаа ядрал, техникийн ачаалал болон хэт үйлдвэрлэлийн эрсдэлийг хянах шаардлагатай.",
        fleetBreakdown:
          "{scenario}: {mineName} уурхайн тээвэрлэлтийн хүчин чадал буурсан байна. Техникийн ашиглалт {fleetPerformance}% болж, өчигдрөөс {fleetTrend} өөрчлөгдсөн. Засварын сэргэлтийн төлөвлөлт болон техникийн бэлэн байдлыг өнөөдрийн үйл ажиллагааны нэн тэргүүний асуудал болгох шаардлагатай.",
        plantBottleneck:
          "{scenario}: Боловсруулалтын гүйцэтгэл үйл ажиллагааг хязгаарлаж байна. Үйлдвэрийн гүйцэтгэл {plantPerformance}% болж, өчигдрөөс {plantTrend} өөрчлөгдсөн. Бутлуур, тээрэм болон боловсруулалтын хүчин чадлын хязгаарлалтыг нэн даруй сэргээхэд төвлөрөх шаардлагатай.",
        safetyIncident:
          "{scenario}: Бүртгэгдэх аюулгүй ажиллагааны тохиолдол илэрсэн. Удирдлагын анхаарлыг тохиолдлын шалгалт, залруулах арга хэмжээний баталгаажуулалт болон талбай дахь харагдахуйц манлайлалд нэн даруй шилжүүлэх шаардлагатай.",
        weatherDelay:
          "{scenario}: Үйл ажиллагаа цаг агаарын дарамтад байна. Хүдрийн нийлүүлэлт болон хөрс хуулалт төлөвлөгөөнөөс доогуур, хөрс хуулалт өчигдрөөс {wasteTrend} өөрчлөгдсөн. Замын сэргэлт, усны менежмент болон аюулгүй ажиллагааны хяналтыг нэн тэргүүнд хэрэгжүүлэх шаардлагатай.",
        winterOperations:
          "{scenario}: {mineName} уурхай хүйтний нөхцөлд ажиллаж байна. Техникийн бүтээмж {fleetTrend} өөрчлөгдөж, хөрс хуулалт төлөвлөгөөнөөс доогуур байна. Хүйтэн асаалтын бэлэн байдал, замын мөсний хяналт, ээлжийн бүтээмж болон засварын хариу арга хэмжээний хүчин чадалд төвлөрөх шаардлагатай.",
        stable:
          "{mineName} уурхай демо горимын хүлээгдэж буй босго үзүүлэлтийн хүрээнд ажиллаж байна. Үйлдвэрлэл, техник, үйлдвэр, аюулгүй ажиллагаа болон хүний нөөцийн үзүүлэлтүүдийг үргэлжлүүлэн хянана уу.",
      },
 
      staticPriorityActions: {
        reviewLoadingConstraints:
          "Өдрийн үйл ажиллагааны хяналтаар ачилтын хязгаарлалтыг шалгах",
        confirmMaintenanceRecovery:
          "Чухал техникийн засварын сэргэлтийн төлөвлөгөөг баталгаажуулах",
      },
 
      kpiDefinitions: {
        ore: {
          name: "Хүдрийн олборлолтын гүйцэтгэл",
          driver1: "Өдрийн уурхайн төлөвлөгөөтэй харьцуулсан хүдрийн нийлүүлэлт",
          driver2: "Техникийн бэлэн байдал болон ачих төхөөрөмжийн бүтээмж",
          driver3: "Бутлуурын тэжээлийн тасралтгүй байдал болон материалын чанар",
          recommendation1:
            "Дараагийн ээлжийн төлөвлөгөөнд хамгийн өндөр үнэ цэнтэй хүдрийн хөдөлгөөнийг хамгаална уу.",
          recommendation2:
            "Өдрийн үйл ажиллагааны хяналтаар ачилт болон тээвэрлэлтийн хязгаарлалтыг шалгана уу.",
          recommendation3:
            "Бутлуурын тэжээлийн тасралтгүй байдал болон овоолгын бэлэн байдлыг баталгаажуулна уу.",
        },
        waste: {
          name: "Хөрс хуулалтын гүйцэтгэл",
          driver1: "Тээврийн замын нөхцөл болон циклийн үр ашиг",
          driver2: "Хөрс хуулалтын техникийн хуваарилалт болон диспетчерийн сахилга бат",
          driver3: "Буулгалтын талбайн бэлэн байдал болон бульдозерын дэмжлэг",
          recommendation1:
            "Хязгаарлагдсан хөрс тээврийн замуудыг нэн тэргүүнд сэргээж, замын нөхцөлийг сайжруулна уу.",
          recommendation2:
            "Ээлжийн гол хязгаарлалтад үндэслэн хүдэр болон хөрсний хооронд машинуудыг дахин хуваарилна уу.",
          recommendation3:
            "Дараагийн ээлжээс өмнө буулгалтын багтаамж болон бульдозерын хамрах хүрээг баталгаажуулна уу.",
        },
        fleet: {
          name: "Техникийн гүйцэтгэл",
          driver1: "Хөдөлгөөнт техникийн бэлэн байдал болон төлөвлөгдөөгүй зогсолт",
          driver2: "Дарааллын хугацаа, сул зогсолт болон диспетчерийн үр ашиг",
          driver3: "Операторын хүрэлцээ болон ээлж солилтын алдагдал",
          recommendation1:
            "Техникийн хамгийн их зогсолтын тохиолдлуудад хариуцсан эзэн томилно уу.",
          recommendation2:
            "Диспетчерийн зөрүү болон хэт их дарааллын хугацааг шалгана уу.",
          recommendation3:
            "Дараагийн засварын цонхоор техникийн бэлэн байдлыг хамгаална уу.",
        },
        plant: {
          name: "Үйлдвэрийн гүйцэтгэл",
          driver1: "Бутлуур болон тээрмийн ашиглалтын бэлэн байдал",
          driver2: "Тэжээлийн тасралтгүй байдал, хольцын тогтвортой байдал болон хүдрийн шинж чанар",
          driver3: "Төлөвлөгөөт болон төлөвлөгдөөгүй боловсруулалтын саатал",
          recommendation1:
            "Боловсруулалтын ахлах ажилтантай хамгийн том хүчин чадлын алдагдлыг шалгана уу.",
          recommendation2:
            "Тэжээлийн хольц болон овоолгын нөхөн дүүргэлтийг тогтворжуулна уу.",
          recommendation3:
            "Дараагийн хязгаарлагдсан үйлдвэрийн тоног төхөөрөмжийн сэргээх арга хэмжээг баталгаажуулна уу.",
        },
        safety: {
          name: "Аюулгүй ажиллагааны тохиолдол",
          driver1: "Чухал хяналтын баталгаажуулалт болон талбайн манлайлал",
          driver2: "Үйл ажиллагааны нөхцөл болон ажлын эрсдэлийн өөрчлөлт",
          driver3: "Залруулах арга хэмжээний чанар болон хаалт",
          recommendation1:
            "Дараагийн ээлжийн хамгийн өндөр эрсдэлтэй ажлуудын чухал хяналтыг баталгаажуулна уу.",
          recommendation2:
            "Хугацаа хэтэрсэн аюулгүй ажиллагааны арга хэмжээг хариуцсан удирдлагад шат ахиулна уу.",
          recommendation3:
            "Идэвхтэй ажлын талбайд харагдахуйц удирдлагын манлайллыг баталгаажуулна уу.",
        },
        mineHealth: {
          name: "Уурхайн нэгдсэн төлөвийн үнэлгээ",
          driver1: "Төлөвлөгөөтэй харьцуулсан үйлдвэрлэлийн гүйцэтгэл",
          driver2: "Техник болон үйлдвэрийн үйл ажиллагааны тогтвортой байдал",
          driver3: "Аюулгүй ажиллагааны гүйцэтгэл болон ноцтой эрсдэлийн өртөлт",
          recommendation1:
            "Уурхайн нэгдсэн төлөвийн үнэлгээнд хамгийн их сөргөөр нөлөөлж буй хүчин зүйлийг нэн тэргүүнд шийдвэрлэнэ үү.",
          recommendation2:
            "Үйл ажиллагаа болон засварын багуудын хооронд нөхөн сэргээх арга хэмжээг уялдуулна уу.",
          recommendation3:
            "Тэргүүлэх үзүүлэлтүүдийг хянаж, арга хэмжээ бүрийн хариуцсан эзнийг баталгаажуулна уу.",
        },
      },
 
      kpiDetailDynamic: {
        executiveInsight:
          "{mineName} уурхайн {kpiName} одоогоор {currentValue}{unit}, зорилт {target}{unit} байна. {scenario} сценари нөхцөлд удирдлагын гол анхаарал нь үйл ажиллагааны сахилга батыг хамгаалахын зэрэгцээ энэ KPI-д туссан хамгийн чухал хязгаарлалтыг шийдвэрлэхэд чиглэнэ.",
        forecastHigh:
          "Яаралтай залруулах арга хэмжээ авахгүй бол энэ KPI дараагийн үйл ажиллагааны хугацаанд цаашид муудаж болзошгүй.",
        forecastMedium:
          "Зөвлөмжит арга хэмжээнүүдийг дараагийн ээлжийн циклд хэрэгжүүлбэл гүйцэтгэл зорилтын түвшин рүү сэргэх боломжтой.",
        forecastLow:
          "Үйл ажиллагааны хяналт болон төлөвлөсөн арга хэмжээг хадгалбал одоогийн гүйцэтгэл тогтвортой байх төлөвтэй.",
      },
    },
 
    executiveInsights: {
      "ariaLabel": "AI удирдлагын дүгнэлт",
      "eyebrow": "Шийдвэр дэмжих AI шинжилгээ",
      "title": "AI удирдлагын дүгнэлт",
      "demoScenario": "Демо сценари",
      "liveIntelligence": "Бодит үеийн шинжилгээ",
      "noHeadline": "Одоогоор удирдлагын дүгнэлтийн гарчиг байхгүй байна.",
      "reportingPeriodUnavailable": "Тайлант хугацааны мэдээлэл байхгүй",
      "insightsCount": "{count} удирдлагын дүгнэлт",
      "refreshAria": "Удирдлагын дүгнэлтийг шинэчлэх",
      "loading": "AI удирдлагын дүгнэлтийг уншиж байна...",
      "unavailable": "Удирдлагын дүгнэлт боломжгүй",
      "loadError": "AI удирдлагын дүгнэлтийг ачаалах боломжгүй байна.",
      "empty": "Одоогоор удирдлагын дүгнэлт байхгүй байна.",
      "executiveHeadline": "Гол дүгнэлт",
      "scenarios": {
        "highPerformingMine": "Өндөр гүйцэтгэлтэй уурхай",
        "fleetBreakdown": "Техникийн эвдрэл",
        "plantBottleneck": "Үйлдвэрийн хязгаарлалт",
        "safetyIncident": "Аюулгүй ажиллагааны тохиолдол",
        "weatherDelay": "Их бороо / Цаг агаарын саатал",
        "winterOperations": "Өвлийн ажиллагаа"
      }
    },
 
    predictionSummary: {
      "ariaLabel": "Урьдчилсан төлөв",
      "sprintLabel": "Спринт 10.19",
      "title": "Урьдчилсан төлөв",
      "subtitle": "Дараагийн 3 ээлжийн үйл ажиллагааны төлөв.",
      "forecastGenerated": "Таамаг үүсгэсэн",
      "notGenerated": "Үүсгээгүй",
      "refreshing": "Шинэчилж байна",
      "refreshForecasts": "Таамгийг шинэчлэх",
      "loadingTitle": "Урьдчилан таамаглах шинжилгээг уншиж байна",
      "loadingMessage": "Сүүлийн KPI гүйцэтгэлийг шинжилж, дараагийн гурван ээлжийн таамгийг үүсгэж байна.",
      "errorTitle": "Таамгийг ачаалж чадсангүй",
      "loadError": "Урьдчилан таамаглах шинжилгээг ачаалах боломжгүй байна.",
      "tryAgain": "Дахин оролдох",
      "executiveForecast": "Удирдлагын төлөв",
      "executiveForecastOutlook": "Удирдлагын урьдчилсан төлөв",
      "forecastHorizon": "Хугацаа: дараагийн 3 ээлж",
      "overallConfidence": "Итгэлцлийн түвшин",
      "availableForecasts": "Бэлэн таамаг",
      "dataQuality": "Өгөгдлийн чанар",
      "outlook": {
        "improving": "Сайжирч байна",
        "attentionRequired": "Анхаарал шаардлагатай",
        "stable": "Тогтвортой",
        "insufficientData": "Өгөгдөл хангалтгүй",
        "unavailable": "Боломжгүй"
      },
      "dataQualityStatus": {
        "good": "Сайн",
        "fair": "Дунд",
        "poor": "Муу",
        "complete": "Бүрэн",
        "partial": "Хэсэгчилсэн",
        "limited": "Хязгаарлагдмал",
        "unavailable": "Боломжгүй",
        "unknown": "Тодорхойгүй"
      }
    },
 
    predictionCard: {
      "operationalKpi": "Үйл ажиллагааны KPI",
      "current": "Одоогийн",
      "threeShiftChange": "3 ээлжийн өөрчлөлт",
      "percentagePoints": "п.п.",
      "nextShift": "Дараагийн ээлж",
      "shiftPlus2": "Ээлж +2",
      "shiftPlus3": "Ээлж +3",
      "forecastConfidence": "Таамгийн итгэлцэл",
      "confidenceAria": "Таамгийн итгэлцэл {confidence}%",
      "historyPoints": "{count} түүхэн өгөгдлийн цэгт үндэслэв",
      "forecastUnavailable": "Таамаг боломжгүй",
      "additionalHistoryRequired": "Таамаг үүсгэхийн өмнө KPI-ийн нэмэлт түүхэн өгөгдөл шаардлагатай.",
      "trend": {
        "improving": "Сайжирч байна",
        "declining": "Буурч байна",
        "stable": "Тогтвортой",
        "unavailable": "Боломжгүй"
      },
      "ribbon": {
        "unavailable": "Боломжгүй",
        "executiveFocus": "Анхаарах",
        "criticalForecast": "Ноцтой төлөв",
        "improving": "Сайжирч байна",
        "watchList": "Анхаарах"
      },
      "health": {
        "unavailable": "Боломжгүй",
        "healthy": "Хэвийн сайн",
        "watch": "Анхаарах",
        "critical": "Ноцтой"
      }
    },
 
    predictionRecommendation: {
      "title": "AI санал болгосон арга хэмжээ",
      "expectedBenefit": "Хүлээгдэж буй үр өгөөж",
      "suggestedOwner": "Хариуцах баг",
      "status": {
        "dataRequired": "Өгөгдөл шаардлагатай",
        "priorityAction": "Нэн тэргүүний ажил",
        "maintainMomentum": "Сайн гүйцэтгэлийг хадгалах",
        "monitor": "Хянах",
        "maintainControls": "Одоогийн хяналтыг хадгалах",
        "executiveReview": "Удирдлагаар хянах",
        "validateForecast": "Таамгийг нягтлах"
      },
      "owner": {
        "dataReporting": "Өгөгдөл ба тайлагналын баг",
        "miningOperations": "Уурхайн үйл ажиллагаа",
        "maintenanceDispatch": "Засвар ба диспетчер",
        "processingOperations": "Боловсруулах үйлдвэрийн үйл ажиллагаа",
        "hseOperations": "ХАБЭА ба үйл ажиллагаа",
        "mineManagement": "Уурхайн удирдлагын баг",
        "operationalOwner": "Үйл ажиллагааны хариуцагч"
      },
      "dataRequired": {
        "action": "Таамагт үндэслэн арга хэмжээ авахаас өмнө нэмэлт түүхэн KPI өгөгдөл ачаална уу.",
        "benefit": "Таамгийн найдвартай байдлыг сайжруулж, үйл ажиллагааны зөвлөмж гаргах боломж бүрдүүлнэ."
      },
      "ore": {
        "declining": {
          "action": "Дараагийн ээлжээс өмнө экскаваторын бэлэн байдал, хүдэр ил гаргалт, олборлолтын дараалал болон бутлуурын тэжээлийн хязгаарлалтыг шалгана уу.",
          "benefit": "Таамагласан үйлдвэрлэлийн бууралтыг багасгаж, хүдрийн нийлүүлэлтийг төлөвлөгөөтэй нийцүүлэн хамгаална."
        },
        "improving": {
          "action": "Одоогийн хүдэр олборлолтын дарааллыг хадгалж, экскаватор болон бутлуурын гүйцэтгэлийг хянана уу.",
          "benefit": "Одоогийн үйл ажиллагааны хэмнэлийг хамгаалан үйлдвэрлэлийн гүйцэтгэлийг тогтвортой хадгална."
        },
        "stable": {
          "action": "Дараагийн гурван ээлжийн хүдэр ил гаргалт, экскаваторын хуваарилалт болон бутлуурын тэжээлийн бэлэн байдлыг баталгаажуулна уу.",
          "benefit": "Тогтвортой гүйцэтгэл буурах хандлагад орохоос сэргийлнэ."
        }
      },
      "waste": {
        "declining": {
          "action": "Машины хуваарилалт, тээврийн замын саатал, буулгалтын талбайн боломж болон хөрс хуулалтын тэргүүлэх ажлыг шалгана уу.",
          "benefit": "Хөрс хуулалтын явцыг хамгаалж, хуваарийн тасалдлыг бууруулна."
        },
        "stable": {
          "action": "Одоогийн машины хуваарилалтыг хадгалж, тээврийн зам болон буулгалтын талбайн хязгаарлалтыг үргэлжлүүлэн хянана уу.",
          "benefit": "Хөрс хуулалтыг богино хугацааны уурхайн төлөвлөгөөтэй нийцүүлнэ."
        }
      },
      "fleet": {
        "declining": {
          "action": "Чухал машинуудын засварыг нэн тэргүүнд хийж, диспетчерийн саатал болон ашиглалтын алдагдлыг дараагийн ээлжээс өмнө шалгана уу.",
          "benefit": "Техникийн хүчин чадлыг сэргээж, бэлэн байдал болон ашиглалтын таамагласан бууралтыг багасгана."
        },
        "improving": {
          "action": "Техникийн найдвартай байдлыг хянахын зэрэгцээ одоогийн диспетчер ба засварын хяналтыг хадгална уу.",
          "benefit": "Техникийн гүйцэтгэлийг хадгалж, үйлдвэрлэлийн хүчин чадлыг хамгаална."
        },
        "stable": {
          "action": "Машины бэлэн байдал, ашиглалт, сул зогсолт болон удахгүй болох засварын эрсдэлийг шалгана уу.",
          "benefit": "Тогтвортой техникийн гүйцэтгэл буурахаас сэргийлнэ."
        }
      },
      "plant": {
        "declining": {
          "action": "Боловсруулалтын хүчин чадлын саад, металл авалтын алдагдал, тэжээлийн хэлбэлзэл болон төлөвлөсөн зогсолтыг шалгана уу.",
          "benefit": "Таамагласан гүйцэтгэлийн алдагдлыг багасгаж, боловсруулалтын гарцыг хамгаална."
        },
        "stable": {
          "action": "Одоогийн ажиллагааны тохиргоог хадгалж, боловсруулалт, металл авалт болон тэжээлийн тогтвортой байдлыг хянана уу.",
          "benefit": "Таамгийн хугацаанд үйлдвэрийн гүйцэтгэлийг хадгална."
        }
      },
      "safety": {
        "declining": {
          "action": "Дараагийн ээлжээс өмнө тохиолдол, осолд дөхсөн тохиолдол, ноцтой эрсдэлийн хяналт болон удирдагчийн талбайн баталгаажуулалтыг шалгана уу.",
          "benefit": "Урьдчилан сэргийлэх хяналтыг бэхжүүлж, өндөр үр дагавартай эрсдэлийн өртөлтийг бууруулна."
        },
        "stable": {
          "action": "Одоогийн ноцтой эрсдэлийн хяналтыг хадгалж, аюулгүй ажиллагааны тэргүүлэх үзүүлэлтүүдийг үргэлжлүүлэн хянана уу.",
          "benefit": "Таамгийн хугацаанд аюулгүй ажиллагааны сайн гүйцэтгэлийг хадгална."
        }
      },
      "health": {
        "declining": {
          "action": "Буурч буй KPI-ийн нөлөөлөгч хүчин зүйлсийг шалгаж, хамгийн өндөр эрсдэлтэй үйл ажиллагааны хязгаарлалтад хариуцагч томилно уу.",
          "benefit": "Бууралт олон үйл ажиллагааны чиглэлд нөлөөлөхөөс өмнө уурхайн нэгдсэн төлөвийг тогтворжуулна."
        },
        "improving": {
          "action": "Одоогийн үйл ажиллагааны хэмнэлийг хадгалж, тэргүүлэх KPI нөлөөлөгч хүчин зүйлсийг үргэлжлүүлэн хянана уу.",
          "benefit": "Уурхайн нэгдсэн төлөвийн сайжирч буй байдлыг хадгална."
        },
        "stable": {
          "action": "Тэргүүлэх KPI нөлөөлөгч хүчин зүйлсийг шалгаж, үйлдвэрлэл, техник, үйлдвэр, аюулгүй ажиллагааны хяналтад төвлөрнө үү.",
          "benefit": "Уурхайн нэгдсэн төлөвийн тогтвортой таамаг буурах хандлагад орохоос сэргийлнэ."
        }
      },
      "generic": {
        "declining": {
          "action": "Таамагласан бууралтын цаадах үйл ажиллагааны нөлөөлөгч хүчин зүйлсийг шалгаж, залруулах арга хэмжээний хариуцагч томилно уу.",
          "benefit": "Дараагийн гурван ээлжийн KPI-ийн таамагласан муудалтыг бууруулна."
        },
        "monitor": {
          "action": "Одоогийн хяналтуудыг хадгалж, дараагийн гурван ээлжид KPI-г хянана уу.",
          "benefit": "Одоогийн гүйцэтгэлийг хамгаалж, эрт үеийн муудалтыг илрүүлнэ."
        },
        "validate": {
          "action": "Арга хэмжээ авахаас өмнө үндсэн өгөгдлийг баталгаажуулж, таамгийг шалгана уу.",
          "benefit": "Таамгийн оролтыг баталгаажуулснаар шийдвэрийн чанарыг сайжруулна."
        }
      }
    },
 
    predictionSparkline: {
      "current": "Одоогийн",
      "forecastTrendAria": "Гурван ээлжийн таамгийн хандлага",
      "noForecastAvailable": "Таамаг байхгүй"
    },
 
    executiveForecastRiskStrip: {
      "ariaLabel": "Удирдлагын таамгийн хураангуй",
      "eyebrow": "Урьдчилсан төлөвийн хураангуй",
      "attentionRequired": "Анхаарал шаардлагатай",
      "stablePosition": "Таамгийн төлөв тогтвортой байна",
      "kpisAtRisk": "Эрсдэлтэй KPI",
      "onWatch": "Анхаарах",
      "improving": "Сайжирч байна",
      "primaryRisks": "Гол эрсдэлүүд",
      "noNegativeForecast": "Гурван ээлжийн сөрөг таамаг илрээгүй.",
      "overallConfidence": "Итгэлцлийн түвшин",
      "percentagePoints": "п.п.",
      "confidenceAria": "Таамгийн нийт итгэлцлийн түвшин"
    },
 
    executiveAiInsightCard: {
      "defaultTitle": "AI удирдлагын дүгнэлт",
      "severity": {
        "critical": "Ноцтой",
        "high": "Өндөр ач холбогдолтой",
        "medium": "Дунд ач холбогдолтой",
        "low": "Бага ач холбогдолтой",
        "unavailable": "Ач холбогдлын мэдээлэлгүй"
      },
      "executiveSummary": "Товч дүгнэлт",
      "noExecutiveInterpretation": "Энэ KPI-ийн удирдлагын тайлбар одоогоор байхгүй.",
      "performance": "Гүйцэтгэл",
      "variance": "Зөрүү",
      "performanceTrend": "Гүйцэтгэлийн хандлага",
      "noTrendInformation": "Чиг хандлагын мэдээлэл одоогоор байхгүй.",
      "likelyDriver": "Гол нөлөөлөгч хүчин зүйл",
      "noDriverIdentified": "Материаллаг үйл ажиллагааны нөлөөлөгч хүчин зүйл илрээгүй.",
      "estimatedImpact": "Болзошгүй нөлөө",
      "noNegativeImpact": "Материаллаг сөрөг нөлөө тооцоологдоогүй.",
      "recommendedPriority": "Удирдлагын зөвлөмжит тэргүүлэх чиглэл",
      "continueMonitoring": "Үйл ажиллагааны гүйцэтгэлийг үргэлжлүүлэн хянана уу.",
      "ruleBasedEstimate": "Дүрэмд суурилсан үнэлгээ",
      "sourceBase": "Үйл ажиллагааны KPI хандлага, тохируулсан зорилтууд",
      "and": "болон",
      "confidenceAria": "Удирдлагын дүгнэлтийн итгэлцэл"
    },
 
    executiveKpiDetail: {
      "title": "KPI удирдлагын шинжилгээ",
      "kpiDetail": "KPI дэлгэрэнгүй",
      "liveData": "Бодит үеийн өгөгдөл",
      "last7Days": "Сүүлийн 7 хоног",
      "generating": "Үүсгэж байна...",
      "exportPdf": "PDF экспортлох",
      "closeAria": "KPI дэлгэрэнгүйг хаах",
      "dismissExportSuccess": "Экспорт амжилттай гэсэн мэдэгдлийг хаах",
      "dismissExportError": "Экспортын алдааны мэдэгдлийг хаах",
      "exportSuccess": "Удирдлагын KPI шинжилгээний PDF амжилттай татагдлаа.",
      "exportError": "Удирдлагын KPI PDF үүсгэх боломжгүй байна.",
      "loadErrorTitle": "KPI шинжилгээг ачаалах боломжгүй",
      "retry": "Дахин оролдох",
      "currentValue": "Одоогийн",
      "currentPeriod": "Одоогийн хугацаа",
      "target": "Зорилт",
      "configuredPlan": "Төлөвлөгөө",
      "change": "Өөрчлөлт",
      "versusPreviousPeriod": "Өмнөх хугацаатай харьцуулахад",
      "confidence": "Итгэлцэл",
      "aiAnalysisConfidence": "AI итгэлцэл",
      "performanceTrend": "Гүйцэтгэлийн хандлага",
      "dailyValuesSubtitle": "Сонгосон хугацааны өдрийн утгууд",
      "trendChartAria": "KPI чиг хандлагын график",
      "noTrendValues": "Чиг хандлагын утга байхгүй.",
      "historicalAnalysis": "Өмнөх үеийн шинжилгээ",
      "operationalDrivers": "Гүйцэтгэлд нөлөөлж буй хүчин зүйлс",
      "operationalDriversSubtitle": "Энэ KPI-д нөлөөлж буй холбоотой үйл ажиллагааны нөхцөл",
      "supportingData": "Үндэслэл болсон өгөгдөл",
      "supportingDataSubtitle": "KPI шинжилгээнд ашигласан нотолгоо",
      "executiveStatus": "KPI төлөв",
      "noAnalysis": "KPI шинжилгээ байхгүй.",
      "configuredMine": "Тохируулсан уурхай",
      "medium": "Дунд",
      "operationalDriverFallback": "Үйл ажиллагааны нөлөөлөгч хүчин зүйл {number}",
      "dayFallback": "Өдөр {number}",
      "statusAria": "KPI төлөв: {status}",
      "status": {
        "unavailable": "Төлөв тодорхойгүй",
        "unavailableHeadline": "Гүйцэтгэлийн төлөвийг тооцоолох боломжгүй",
        "unavailableDescription": "Одоогийн гүйцэтгэл эсвэл зорилтын мэдээлэл байхгүй.",
        "aboveTarget": "Зорилтоос дээгүүр",
        "aboveTargetHeadline": "Одоогийн гүйцэтгэл зорилтоос дээгүүр байна",
        "aboveTargetDescription": "Гүйцэтгэл тохируулсан зорилтоос {gap}% илүү байна.",
        "belowTarget": "Зорилтоос доогуур",
        "belowTargetHeadline": "Одоогийн гүйцэтгэл зорилтоос доогуур байна",
        "belowTargetDescription": "Гүйцэтгэл тохируулсан зорилтоос {gap}% хоцорч байна.",
        "nearTarget": "Зорилтод ойр",
        "nearTargetHeadline": "Одоогийн гүйцэтгэл зорилтод ойр байна",
        "nearTargetDescription": "Гүйцэтгэл тохируулсан зорилтын {threshold}%-ийн хүрээнд байна."
      }
    },
 
    executiveRecommendationCard: {
      "defaultTitle": "AI санал болгосон ажлууд",
      "aiDecisionSupport": "AI шийдвэр дэмжлэг",
      "saving": "Хадгалж байна...",
      "defaults": {
        "operations": "Үйл ажиллагаа",
        "nextShift": "Дараагийн ээлж",
        "reviewRecommendation": "Энэ үйл ажиллагааны зөвлөмжийг шалгана уу."
      },
      "priority": {
        "high": "Өндөр ач холбогдолтой",
        "medium": "Дунд ач холбогдолтой",
        "low": "Бага ач холбогдолтой",
        "unavailable": "Ач холбогдлын мэдээлэлгүй"
      },
      "status": {
        "open": "Нээлттэй",
        "inProgress": "Хэрэгжиж байна",
        "completed": "Дууссан",
        "blocked": "Хаалттай"
      },
      "errors": {
        "syncFailed": "Удирдлагын арга хэмжээг синк хийх боломжгүй.",
        "notSynchronized": "Энэ арга хэмжээ backend-тэй синк хийж дуусаагүй байна.",
        "updateFailed": "Арга хэмжээний төлөвийг шинэчлэх боломжгүй."
      },
      "messages": {
        "statusUpdated": "Арга хэмжээний төлөв {status} болж шинэчлэгдлээ."
      },
      "syncing": "Синк хийж байна",
      "collapseAll": "Бүгдийг хураах",
      "expandAll": "Бүгдийг дэлгэх",
      "actionsCount": "{count} арга хэмжээ",
      "actionProgressSummaryAria": "Арга хэмжээний явцын хураангуй",
      "executionOverview": "Хэрэгжилтийн төлөв",
      "actionProgressSummary": "Ажлын явц",
      "completedLower": "дууссан",
      "totalActions": "Нийт ажил",
      "overallCompletion": "Нийт биелэлт",
      "actionCompletionProgressAria": "Арга хэмжээний биелэлтийн явц",
      "completedOfActions": "{total} арга хэмжээнээс {complete} дууссан",
      "linkedTo": "Холбоотой",
      "linkedRootCause": "Холбоотой үндсэн шалтгаан",
      "expectedOperationalBenefit": "Хүлээгдэж буй үр өгөөж",
      "actionWorkflow": "Арга хэмжээний урсгал",
      "updateActionStatus": "Арга хэмжээний төлөвийг шинэчлэх",
      "statusPersistenceNote": "Төлөвийн өөрчлөлт PostgreSQL-д хадгалагдах бөгөөд браузерыг шинэчилсний дараа ч хэвээр байна.",
      "responsibleFunction": "Хариуцах нэгж",
      "recommendedTiming": "Зөвлөмжит хугацаа",
      "loadingActions": "Удирдлагын арга хэмжээг ачаалж байна",
      "noImmediateActions": "Яаралтай арга хэмжээ шаардлагагүй",
      "synchronizingRecommendations": "AI зөвлөмжийг PostgreSQL-тэй синк хийж байна.",
      "noAdditionalRecommendation": "Одоогийн KPI гүйцэтгэл нэмэлт AI зөвлөмж шаардлагагүй байна."
    },
 
    executiveRootCauseCard: {
      "defaultTitle": "Үндсэн шалтгаан",
      "aiDiagnosticAnalysis": "AI шалтгааны шинжилгээ",
      "collapseAll": "Бүгдийг хураах",
      "expandAll": "Бүгдийг дэлгэх",
      "identifiedCount": "{count} илэрсэн",
      "defaults": {
        "operations": "Үйл ажиллагаа",
        "operationalConstraint": "Үйл ажиллагааны хязгаарлалт"
      },
      "impact": {
        "high": "Өндөр нөлөө",
        "medium": "Дунд нөлөө",
        "low": "Бага нөлөө",
        "unavailable": "Нөлөөний мэдээлэлгүй"
      },
      "confidenceValue": "{confidence}% итгэлцэл",
      "confidenceUnavailable": "Итгэлцлийн мэдээлэлгүй",
      "supportingEvidence": "Үндэслэл",
      "expectedOperationalImpact": "Үйл ажиллагаанд үзүүлэх нөлөө",
      "responsibleFunction": "Хариуцах нэгж",
      "aiConfidence": "AI итгэлцэл",
      "aiConfidenceAria": "{title}-ийн AI итгэлцэл",
      "noMaterialRootCauses": "Материаллаг үндсэн шалтгаан илрээгүй",
      "noSignificantConstraint": "Одоогийн KPI гүйцэтгэл мэдэгдэхүйц үйл ажиллагааны хязгаарлалт байгааг харуулахгүй байна."
    },
 
    historicalAnalysisCard: {
      "defaultTitle": "Өмнөх үеийн шинжилгээ",
      "trendLabel": "Хандлага",
      "rollingAverage": "Хөдөлгөөнт дундаж",
      "volatilityLabel": "Хэлбэлзэл",
      "previous": "Өмнөх",
      "change": "Өөрчлөлт",
      "aiTrendSummary": "AI хандлагын дүгнэлт",
      "summary": "Нийт хандлага {trend}. Гулсах дундаж {average}, хэлбэлзэл {volatility}.",
      "trend": {
        "stable": "Тогтвортой",
        "improving": "Сайжирч байна",
        "declining": "Буурч байна"
      },
      "volatility": {
        "low": "Бага",
        "medium": "Дунд",
        "high": "Өндөр"
      }
    },
 
    operationalDriversGrid: {
      "defaultTitle": "Үйл ажиллагааны нөлөөлөгч хүчин зүйлс",
      "defaultSubtitle": "Энэ KPI-д нөлөөлж буй холбоотой үйл ажиллагааны нөхцөл",
      "defaultEmptyMessage": "Энэ KPI-ийн үйл ажиллагааны нөлөөлөгч хүчин зүйлийн өгөгдөл байхгүй.",
      "driverFallback": "Үйл ажиллагааны нөлөөлөгч хүчин зүйл {number}",
      "driverCountSingle": "{count} хүчин зүйл",
      "driverCountPlural": "{count} хүчин зүйл",
      "loadingAria": "{title} ачаалж байна",
      "noAnalysis": "Нөлөөлөгч хүчин зүйлийн шинжилгээ байхгүй",
      "noChangeData": "Өөрчлөлтийн өгөгдөл байхгүй",
      "viewDetails": "Нөлөөлөгч хүчин зүйлийн дэлгэрэнгүй",
      "openDetailsAria": "{name}-ийн дэлгэрэнгүйг нээх",
      "impact": {
        "critical": "Ноцтой",
        "high": "Өндөр",
        "medium": "Дунд",
        "low": "Бага",
        "unrated": "Үнэлээгүй"
      }
    },
 
    supportingDataTable: {
      "defaultTitle": "Дэмжих өгөгдөл",
      "defaultSubtitle": "KPI шинжилгээнд ашигласан нотолгоо",
      "defaultEmptyMessage": "Энэ KPI-ийн дэмжих өгөгдөл байхгүй.",
      "rowFallback": "Мөр {number}",
      "rowCountSingle": "{count} мөр",
      "rowCountPlural": "{count} мөр",
      "export": "Экспорт",
      "exportAria": "Дэмжих өгөгдлийг экспортлох",
      "loadingAria": "Дэмжих өгөгдлийг ачаалж байна",
      "noData": "Дэмжих өгөгдөл байхгүй",
      "date": "Огноо",
      "actual": "Гүйцэтгэл",
      "plan": "Төлөвлөгөө",
      "variance": "Зөрүү",
      "percentOfPlan": "Төлөвлөгөөний %"
    },
 
    relatedExecutiveActions: {
      "eyebrow": "Холбогдсон удирдлагын аналитик",
      "title": "Холбоотой удирдлагын арга хэмжээ",
      "subtitle": "Энэ KPI-тай холбоотой бодит үеийн удирдлагын арга хэмжээнүүд.",
      "newAction": "Шинэ арга хэмжээ",
      "refresh": "Шинэчлэх",
      "refreshAria": "Холбоотой удирдлагын арга хэмжээг шинэчлэх",
      "openActionCenter": "Арга хэмжээний төвийг нээх",
      "summary": {
        "total": "Нийт",
        "completion": "Биелэлт"
      },
      "status": {
        "open": "Нээлттэй",
        "inProgress": "Хэрэгжиж байна",
        "completed": "Дууссан",
        "blocked": "Хаалттай"
      },
      "priority": {
        "critical": "Ноцтой",
        "high": "Өндөр",
        "medium": "Дунд",
        "low": "Бага"
      },
      "loadingTitle": "Удирдлагын арга хэмжээг ачаалж байна",
      "loadingMessage": "Энэ KPI-ийн бодит арга хэмжээний өгөгдлийг авч байна.",
      "errorTitle": "Удирдлагын арга хэмжээг ачаалж чадсангүй",
      "retry": "Дахин оролдох",
      "emptyTitle": "Холбоотой удирдлагын арга хэмжээ одоогоор алга",
      "emptyMessage": "Энэ KPI-аас үүсгэсэн арга хэмжээнүүд энд автоматаар харагдана.",
      "untitledAction": "Гарчиггүй удирдлагын арга хэмжээ",
      "updateStatusAria": "{title}-ийн төлөвийг шинэчлэх",
      "ownerNotAssigned": "Хариуцагч томилоогүй",
      "noDueDate": "Дуусах огноо байхгүй",
      "rootCause": "Үндсэн шалтгаан {cause}",
      "expectedBenefit": "Хүлээгдэж буй үр өгөөж",
      "updatingStatus": "Төлөвийг шинэчилж байна…"
    },
 
    executiveActionAnalytics: {
      title: "Удирдлагын арга хэмжээний шинжилгээ",
      subtitle:
        "Удирдлагын арга хэмжээний гүйцэтгэл, хариуцлага болон хэрэгжилтийн шинжилгээ.",
 
      refreshAnalytics: "Шинжилгээг шинэчлэх",
      refreshing: "Шинэчилж байна...",
      retry: "Дахин оролдох",
 
      completionRate: "Хэрэгжилтийн хувь",
      completionSubtitle:
        "{total} арга хэмжээнээс {completed} нь хэрэгжсэн",
 
      averageDaysToClose: "Хаах дундаж хоног",
      averageResolutionTime: "Арга хэмжээг шийдвэрлэж хаах дундаж хугацаа",
 
      overdueActions: "Хугацаа хэтэрсэн арга хэмжээ",
      overdueActionsSubtitle: "Дуусах хугацаа хэтэрсэн арга хэмжээнүүд",
 
      criticalActions: "Ноцтой арга хэмжээ",
      criticalActionsSubtitle: "Яаралтай анхаарал шаардлагатай арга хэмжээнүүд",
 
      priorityDistribution: "Эрэмбийн хуваарилалт",
      priorityDistributionSubtitle:
        "Одоогийн арга хэмжээнүүдийг удирдлагын эрэмбээр ангилсан байдал.",
      noPriorityAnalytics: "Эрэмбийн шинжилгээний мэдээлэл байхгүй байна.",
 
      statusDistribution: "Төлөвийн хуваарилалт",
      statusDistributionSubtitle:
        "Одоогийн арга хэмжээнүүдийг хэрэгжилтийн төлөвөөр ангилсан байдал.",
      noStatusAnalytics: "Төлөвийн шинжилгээний мэдээлэл байхгүй байна.",
 
      topActionOwners: "Хамгийн олон арга хэмжээ хариуцагчид",
      topActionOwnersSubtitle:
        "Хамгийн олон арга хэмжээ хариуцан хэрэгжүүлж буй эзэд.",
      noOwnerAnalytics: "Хариуцагчийн шинжилгээний мэдээлэл байхгүй байна.",
 
      topKpiCategories: "Гол KPI ангиллууд",
      topKpiCategoriesSubtitle:
        "Удирдлагын хамгийн олон арга хэмжээ үүсгэж буй үйл ажиллагааны чиглэлүүд.",
      noKpiCategoryAnalytics:
        "KPI ангиллын шинжилгээний мэдээлэл байхгүй байна.",
 
      priorityCritical: "Ноцтой",
      priorityHigh: "Өндөр",
      priorityMedium: "Дунд",
      priorityLow: "Бага",
 
      statusOpen: "Нээлттэй",
      statusInProgress: "Хэрэгжиж байна",
      statusCompleted: "Дууссан",
      statusBlocked: "Саатсан",
 
      unknown: "Тодорхойгүй",
    },
 
    executiveActionSummary: {
      executionOverview: "Гүйцэтгэлийн тойм",
      selectCardToFilter:
        "Карт сонгож удирдлагын арга хэмжээний хүснэгтийг шүүнэ үү.",
      summaryFilterActive: "Тоймын шүүлтүүр идэвхтэй",
 
      totalActions: "Нийт арга хэмжээ",
      allExecutiveActions: "Удирдлагын бүх арга хэмжээ",
      open: "Нээлттэй",
      notYetStarted: "Хараахан эхлээгүй",
      inProgress: "Хэрэгжиж байна",
      currentlyBeingExecuted: "Одоогоор хэрэгжүүлж байна",
      completed: "Дууссан",
      successfullyClosed: "Амжилттай хаагдсан",
      blocked: "Саатсан",
      requiresIntervention: "Удирдлагын оролцоо шаардлагатай",
      completionRate: "Гүйцэтгэлийн хувь",
      overallCompletion: "Нийт гүйцэтгэл",
 
      active: "Идэвхтэй",
      filtering: "Шүүж байна",
      viewActions: "Арга хэмжээг харах",
 
      executiveActionCompletion: "Удирдлагын арга хэмжээний гүйцэтгэл",
      loadingActionProgress:
        "Арга хэмжээний гүйцэтгэлийг уншиж байна...",
      actionsCompletedProgress:
        "{total} арга хэмжээнээс {completed} нь дууссан",
 
      deliveryAccountability: "Хэрэгжилт ба хариуцлага",
      deliveryDescription:
        "Хугацаатай арга хэмжээ, тэргүүлэх эрсдэл болон хаалтын гүйцэтгэл.",
 
      dueToday: "Өнөөдөр дуусах",
      actionsRequiringAttentionToday:
        "Өнөөдөр анхаарал шаардлагатай арга хэмжээ",
      overdue: "Хугацаа хэтэрсэн",
      pastDueAndStillActive:
        "Хугацаа хэтэрсэн боловч идэвхтэй хэвээр",
      highPriority: "Өндөр ач холбогдолтой",
      criticalAndHighActiveActions:
        "Ноцтой болон өндөр ач холбогдолтой идэвхтэй арга хэмжээ",
      completedThisMonth: "Энэ сард дууссан",
      actionsClosedThisMonth: "Энэ сард хаагдсан арга хэмжээ",
      averageCloseTime: "Хаалтын дундаж хугацаа",
      averageDaysCreationToClosure:
        "Үүсгэснээс хаах хүртэлх дундаж хоног",
      daysValue: "{value} хоног",
    },
 
    executiveActionFilters: {
      title: "Удирдлагын арга хэмжээг шүүх",
      subtitle:
        "Түлхүүр үг, төлөв, ач холбогдол эсвэл хариуцагчаар хүснэгтийг шүүнэ.",
      clearFilters: "Шүүлтүүр цэвэрлэх",
      search: "Хайх",
      searchActions: "Арга хэмжээ хайх",
      status: "Төлөв",
      allStatuses: "Бүх төлөв",
      open: "Нээлттэй",
      toDo: "Хийх",
      inProgress: "Хэрэгжиж байна",
      blocked: "Саатсан",
      completed: "Дууссан",
      priority: "Ач холбогдол",
      allPriorities: "Бүх ач холбогдол",
      critical: "Ноцтой",
      high: "Өндөр",
      medium: "Дунд",
      low: "Бага",
      owner: "Хариуцагч",
      allOwners: "Бүх хариуцагч",
    },
 

    executiveActionDialog: {
      editTitle:
        "Удирдлагын арга хэмжээг засах",
      createTitle:
        "Удирдлагын арга хэмжээ үүсгэх",
      editSubtitle:
        "Хариуцагч, эрэмбэ, дуусах хугацаа болон хэрэгжилтийн төлөвийг шинэчилнэ.",
      createSubtitle:
        "Удирдлагын хяналтад зориулсан шинэ үйл ажиллагааны арга хэмжээ үүсгэнэ.",
      closeDialog: "Цонхыг хаах",

      actionDetails:
        "Арга хэмжээний мэдээлэл",
      actionTitle:
        "Арга хэмжээний нэр",
      actionTitlePlaceholder:
        "Жишээ: Экскаваторын эвдрэлийг шалгах",
      actionTitleHelper:
        "Тодорхой, үр дүнд чиглэсэн арга хэмжээний нэр ашиглана уу.",

      description: "Тайлбар",
      descriptionPlaceholder:
        "Асуудал, хүлээгдэж буй үр дүн болон чухал нөхцөл байдлыг тайлбарлана уу.",
      characterCount:
        "{count}/{max} тэмдэгт",

      ownershipAndExecution:
        "Хариуцлага ба хэрэгжилт",
      actionOwner:
        "Арга хэмжээний хариуцагч",
      actionOwnerPlaceholder:
        "Жишээ: Засварын ахлах ажилтан",
      actionOwnerHelper:
        "Арга хэмжээг хэрэгжүүлэх хариуцлагатай ажилтан эсвэл албан тушаал.",

      dueDate: "Дуусах огноо",
      dueDateHelper:
        "Зорилтот дуусах огноо.",

      priorityLabel: "Эрэмбэ",
      priorityHelper:
        "Энэ арга хэмжээний үйл ажиллагааны ач холбогдол.",

      statusLabel: "Төлөв",
      statusHelper:
        "Одоогийн хэрэгжилтийн төлөв.",

      categoryLabel: "Ангилал",
      categoryHelper:
        "Шүүлтүүр болон тайлагналд ашиглана.",

      sourceLabel: "Эх үүсвэр",
      sourceEditHelper:
        "Энэ арга хэмжээ анх хэрхэн үүссэнийг харуулна.",
      sourceCreateHelper:
        "Менежерийн шинээр үүсгэсэн арга хэмжээ Гараар гэсэн эх үүсвэртэй хадгалагдана.",

      liveKpiContext:
        "Live KPI контекст",

      manualActionTitle:
        "Гараар үүсгэсэн удирдлагын арга хэмжээ",
      manualActionDescription:
        "Энэ арга хэмжээ менежерийн гараар үүсгэсэн арга хэмжээ хэлбэрээр бүртгэгдэж, хадгалсны дараа Удирдлагын арга хэмжээний төвд харагдана.",

      cancel: "Цуцлах",
      updating:
        "Шинэчилж байна...",
      creating:
        "Үүсгэж байна...",
      saveChanges:
        "Өөрчлөлтийг хадгалах",
      createAction:
        "Арга хэмжээ үүсгэх",

      validation: {
        actionTitleRequired:
          "Арга хэмжээний нэр шаардлагатай.",
        ownerRequired:
          "Арга хэмжээний хариуцагч шаардлагатай.",
        priorityRequired:
          "Эрэмбэ сонгох шаардлагатай.",
        statusRequired:
          "Төлөв сонгох шаардлагатай.",
        dueDateRequired:
          "Дуусах огноо шаардлагатай.",
      },

      priority: {
        critical: "Ноцтой",
        high: "Өндөр",
        medium: "Дунд",
        low: "Бага",
      },

      status: {
        open: "Нээлттэй",
        toDo: "Хийх",
        inProgress: "Хэрэгжиж байна",
        blocked: "Саатсан",
        completed: "Дууссан",
      },

      category: {
        geotechnical: "Геотехник",
        environment: "Байгаль орчин",
        other: "Бусад",
      },
    },

    executiveActionKpiContext: {
      linkedKpi: "Холбогдсон KPI",
      unknown: "Тодорхойгүй",
      onTarget:
        "Зорилтот түвшинд",
      belowTarget:
        "Зорилтот түвшнээс доогуур",

      loading:
        "Live KPI контекстийг ачаалж байна...",
      retry: "Дахин оролдох",
      loadError:
        "Энэ удирдлагын арга хэмжээний Live KPI контекстийг ачаалж чадсангүй.",
      noKpiLinked:
        "Энэ удирдлагын арга хэмжээнд KPI холбогдоогүй байна.",

      liveKpiContext:
        "LIVE KPI КОНТЕКСТ",
      currentValue:
        "Одоогийн утга",
      target: "Зорилт",
      variance: "Зөрүү",
      relatedActions:
        "Холбогдох арга хэмжээ",
      primaryRootCause:
        "Үндсэн шалтгаан",
      rootCauseUnavailable:
        "Энэ KPI контекстийн үндсэн шалтгааны шинжилгээ одоогоор байхгүй байна.",

      backToKpiDashboard:
        "KPI самбар руу буцах",
      clearKpiFilter:
        "KPI шүүлтүүрийг арилгах",
      relatedActionsCount:
        "{count} холбогдох арга хэмжээ",
    },

    executiveActionTable: {
      changeStatus: "Төлөв өөрчлөх",
      updating: "Шинэчилж байна...",
      untitledAction: "Нэргүй удирдлагын арга хэмжээ",
      unassigned: "Хариуцагч томилоогүй",
      operations: "Үйл ажиллагаа",
      noDueDate: "Дуусах хугацаа байхгүй",
      manual: "Гараар",
      overdue: "Хугацаа хэтэрсэн",
      editAction: "Арга хэмжээг засах",
      deleteAction: "Арга хэмжээг устгах",
      emptyTitle: "Удирдлагын арга хэмжээ олдсонгүй",
      emptyMessage:
        "Шинэ арга хэмжээ үүсгэх эсвэл одоогийн арга хэмжээг харахын тулд шүүлтүүрийг өөрчилнө үү.",
      showingSingle: "{count} удирдлагын арга хэмжээ харуулж байна",
      showingPlural: "{count} удирдлагын арга хэмжээ харуулж байна",
 
      columns: {
        action: "Арга хэмжээ",
        category: "Ангилал",
        priority: "Ач холбогдол",
        owner: "Хариуцагч",
        dueDate: "Дуусах хугацаа",
        status: "Төлөв",
        actions: "Үйлдэл",
      },
 
      status: {
        open: "Нээлттэй",
        inProgress: "Хэрэгжиж байна",
        completed: "Дууссан",
        blocked: "Саатсан",
      },
 
      priority: {
        critical: "Ноцтой",
        high: "Өндөр",
        medium: "Дунд",
        low: "Бага",
      },
    },
 
    dynamicKpiNames: {
      mineHealth: "Уурхайн нэгдсэн төлөв",
      oreProduction: "Хүдрийн олборлолт",
      wasteMovement: "Хөрс хуулалт",
      fleetPerformance: "Техникийн гүйцэтгэл",
      plantPerformance: "Үйлдвэрийн гүйцэтгэл",
      safetyPerformance: "Аюулгүй ажиллагааны гүйцэтгэл",
    },
 
    dynamicScenarios: {
      highPerformingMine: "Өндөр гүйцэтгэлтэй уурхай",
      fleetBreakdown: "Техникийн эвдрэл",
      plantBottleneck: "Үйлдвэрийн хязгаарлалт",
      safetyIncident: "Аюулгүй ажиллагааны тохиолдол",
      weatherDelay: "Их бороо / Цаг агаарын саатал",
      winterOperations: "Өвлийн ажиллагаа",
    },
 
    dynamicOutlooks: {
      improving: "Сайжирч байна",
      declining: "Буурч байна",
      stable: "Тогтвортой",
      attentionRequired: "Анхаарал шаардлагатай",
      unavailable: "Боломжгүй",
    },
 
    production: {
      title: "Олборлолт",
      orePlan: "Хүдрийн төлөвлөгөө",
      oreActual: "Хүдрийн гүйцэтгэл",
      wastePlan: "Хөрс хуулалтын төлөвлөгөө",
      wasteActual: "Хөрс хуулалтын гүйцэтгэл",

      operationalIntelligence: "Үйл ажиллагааны мэдээлэл",
      productionPerformance: "Олборлолтын гүйцэтгэл",
      pageSubtitle:
        "Өдрийн хүдрийн олборлолт болон хөрс хуулалтын гүйцэтгэлийг төлөвлөгөөтэй харьцуулсан үзүүлэлт.",
      reportingDate: "Тайлангийн огноо",
      refreshProductionData: "Олборлолтын мэдээллийг шинэчлэх",
      loadingProductionIntelligence:
        "Олборлолтын мэдээллийг уншиж байна...",
      unableToLoadAnalytics:
        "Олборлолтын шинжилгээг ачаалж чадсангүй.",

      dailyProductionStatus: "Өдрийн олборлолтын төлөв",
      abovePlan: "Төлөвлөгөөнөөс давсан",
      nearPlan: "Төлөвлөгөөтэй ойролцоо",
      belowPlan: "Төлөвлөгөөнөөс доогуур",
      statusDescriptionAbovePlan:
        "Олборлолтын гүйцэтгэл одоогоор төлөвлөгөөнд хүрсэн эсвэл давсан байна.",
      statusDescriptionNearPlan:
        "Олборлолтын гүйцэтгэл төлөвлөгөөтэй ойролцоо байгаа тул үйл ажиллагааны хяналтыг үргэлжлүүлэх шаардлагатай.",
      statusDescriptionBelowPlan:
        "Олборлолтын гүйцэтгэл одоогоор төлөвлөгөөнөөс доогуур байгаа тул удирдлагын анхаарал шаардлагатай.",

      oreProduction: "Хүдрийн олборлолт",
      wasteMovement: "Хөрс хуулалт",
      overallMaterialMovement: "Нийт материалын хөдөлгөөн",
      ofPlan: "төлөвлөгөөний",
      combinedPlanAttainment: "Нэгдсэн төлөвлөгөөний биелэлт",

      keyProductionIndicators: "Олборлолтын гол үзүүлэлтүүд",
      currentShiftPerformance:
        "Одоогийн ээлжийн гүйцэтгэлийг төлөвлөгөөтэй харьцуулсан үзүүлэлт.",
      productionDelivery: "Олборлолтын гүйцэтгэл",
      materialMovement: "Материалын хөдөлгөөн",
      overallPerformance: "Нэгдсэн гүйцэтгэл",
      planAttainment: "Төлөвлөгөөний биелэлт",
      plan: "Төлөвлөгөө",
      actual: "Гүйцэтгэл",
      variance: "Зөрүү",

      performanceHistory: "Гүйцэтгэлийн түүх",
      productionPerformanceTrend:
        "Олборлолтын гүйцэтгэлийн чиг хандлага",
      trendSubtitle:
        "Сүүлийн 30 хоногийн бодит болон төлөвлөсөн олборлолтын гүйцэтгэлийн харьцуулалт.",
      chartActualAgainstPlan:
        "бодит гүйцэтгэлийг төлөвлөгөөтэй харьцуулсан, сүүлийн 30 хоног",
      thirtyDayTrend: "30 хоногийн чиг хандлага",

      ore: "Хүдэр",
      waste: "Хөрс",
      atOrAbovePlan: "Төлөвлөгөөнд хүрсэн / давсан",
      actualAtOrAbovePlan: "Гүйцэтгэл ≥ Төлөвлөгөө",
      actualBelowPlan: "Гүйцэтгэл < Төлөвлөгөө",
    },
 
    fleet: {
      title: "Техникийн гүйцэтгэл",

      operationalIntelligence:
        "Үйл ажиллагааны мэдээлэл",

      pageDescription:
        "Үйл ажиллагаанд ашиглагдаж буй техникийн бэлэн байдал болон ашиглалтын гүйцэтгэл.",

      reportingDate:
        "Тайлангийн огноо",

      unavailable:
        "Мэдээлэл байхгүй",

      unableToLoad:
        "Техникийн гүйцэтгэлийн мэдээллийг ачаалж чадсангүй.",

      fleetKpi:
        "Техникийн KPI",

      target:
        "Зорилтот түвшин",

      healthy:
        "Хэвийн",

      attentionRequired:
        "Анхаарал шаардлагатай",

      critical:
        "Ноцтой",

      fleetOperatingStatus:
        "Техникийн үйл ажиллагааны төлөв",

      combinedPerformanceDescription:
        "Бэлэн байдал болон ашиглалтын нэгдсэн гүйцэтгэл.",

      availability:
        "Бэлэн байдал",

      utilization:
        "Ашиглалт",

      fleetPerformance:
        "Техникийн гүйцэтгэл",

      fleetPerformanceTrend:
        "Техникийн гүйцэтгэлийн чиг хандлага",

      chartActualAgainstTarget:
        "бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 30 хоног",

      actual:
        "Гүйцэтгэл",

      variance:
        "Зөрүү",

      atOrAboveTarget:
        "Зорилтот түвшинд хүрсэн / давсан",

      belowTarget:
        "Зорилтот түвшнээс доогуур",

      actualAtOrAboveTarget:
        "Гүйцэтгэл ≥ Зорилт",

      actualBelowTarget:
        "Гүйцэтгэл < Зорилт",

      truckId:
        "Техникийн дугаар",

      intelligence: "Техникийн мэдээлэл",
      sxewCopperOperation: "SX-EW зэсийн үйл ажиллагаа",
      analytics: "Техникийн шинжилгээ",
      notPartOfKpiModel:
        "Энэ үйл ажиллагааны тохируулсан KPI загварт техникийн гүйцэтгэл хамаарахгүй.",
      refreshFleet: "Техникийн мэдээллийг шинэчлэх",
      analyticsNotEnabled:
        "Энэ үйл ажиллагаанд техникийн шинжилгээ идэвхжээгүй байна",
      noDatasetConfigured:
        "Энэ үйл ажиллагааны профайлд техникийн өгөгдөл тохируулагдаагүй байна.",
      activeOperation: "Идэвхтэй үйл ажиллагаа",
      processingPlantSxew: "Боловсруулах үйлдвэр / SX-EW",
      moduleStatus: "Модулийн төлөв",
      notApplicable: "Хамаарахгүй",
      relevantOperationalIntelligence:
        "Холбогдох үйл ажиллагааны мэдээлэл",
      cathodeProduction: "Катодын үйлдвэрлэл",
      processPlant: "Боловсруулах үйлдвэр",
      cuRecovery: "Cu Recovery",
      safety: "Аюулгүй ажиллагаа",
      wasteMovement: "Хөрс хуулалт",
      enableLater:
        "Захиалагч хөдөлгөөнт техник, засвар үйлчилгээ, бэлэн байдал эсвэл ашиглалтын холбогдох өгөгдөл өгсөн тохиолдолд техникийн шинжилгээг дараа идэвхжүүлэх боломжтой.",
      noDatasetAvailable:
        "Энэ үйл ажиллагаанд техникийн өгөгдөл одоогоор байхгүй байна.",
      loadingFleetIntelligence: "Техникийн мэдээллийг ачаалж байна...",
      unableToLoadTrend: "Техникийн түүхэн мэдээллийг ачаалж чадсангүй.",
      backToDashboard: "Хяналтын самбар руу буцах",
      trendRange: "Техникийн чиг хандлагын хугацаа",
      thirtyDaySummary: "30 хоногийн хураангуй",
      ninetyDaySummary: "90 хоногийн хураангуй",
      oneYearSummary: "1 жилийн хураангуй",
      threeYearSummary: "3 жилийн хураангуй",
      fiveYearSummary: "5 жилийн хураангуй",
      chartActualAgainstTarget90:
        "бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 90 хоног",
      chartActualAgainstTarget1Y:
        "долоо хоногийн бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 1 жил",
      chartActualAgainstTarget3Y:
        "сарын бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 3 жил",
      chartActualAgainstTarget5Y:
        "сарын бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 5 жил",
      day: "хоног",
      days: "хоног",
      week: "долоо хоног",
      weeks: "долоо хоног",
      month: "сар",
      months: "сар",
      daysAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан хоног",
      weeksAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан долоо хоног",
      monthsAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан сар",
      daysBelowTarget: "Зорилтоос доогуур хоног",
      weeksBelowTarget: "Зорилтоос доогуур долоо хоног",
      monthsBelowTarget: "Зорилтоос доогуур сар",
      averageAttainment: "Дундаж биелэлт",
      lastSevenDayTrend: "Сүүлийн 7 хоногийн чиг хандлага",
      lastFourWeekTrend: "Сүүлийн 4 долоо хоногийн чиг хандлага",
      lastThreeMonthTrend: "Сүүлийн 3 сарын чиг хандлага",
      comparedPreviousSevenDays: "Өмнөх 7 хоногтой харьцуулсан",
      comparedPreviousFourWeeks: "Өмнөх 4 долоо хоногтой харьцуулсан",
      comparedPreviousThreeMonths: "Өмнөх 3 сартай харьцуулсан",
      noHistoricalData: "Энэ хугацаанд техникийн түүхэн өгөгдөл байхгүй байна.",
      targetsUnavailable: "Энэ үйл ажиллагаанд техникийн зорилтууд тохируулагдаагүй байна.",
      metricsUnavailable: "Энэ үйл ажиллагааны одоогийн техникийн KPI утгууд дутуу байна.",
      improving: "Сайжирч байна",
      declining: "Буурч байна",
      stable: "Тогтвортой",
      combinedPerformance: "нэгдсэн гүйцэтгэл",
      vsTarget: "зорилттой харьцуулсан",
      aiConfidence: "AI итгэлцүүр",
      aiConfidenceHigh: "Өндөр",
      aiConfidenceModerate: "Дунд",
      aiConfidenceSupporting: "Боломжит техникийн өгөгдөлд үндэслэв",
      aiExecutiveInsight: "AI удирдлагын дүгнэлт",
      aiInsightDescription:
        "Боломжит техникийн өгөгдөлд үндэслэсэн удирдлагын түвшний дүгнэлт.",
      priorityLabel: "Анхаарах түвшин",
      aiPriority: {
        high: "Өндөр",
        medium: "Дунд",
        normal: "Хэвийн",
      },
      whatsHappening: "ЮУ БОЛЖ БАЙНА?",
      whyItMatters: "ЯАГААД ЧУХАЛ ВЭ?",
      likelyContributors: "БОЛОМЖИТ НӨЛӨӨЛӨГЧИД",
      managementPriority: "УДИРДЛАГЫН ТЭРГҮҮЛЭХ ЧИГЛЭЛ",
      recommendedManagementPriority: "ЗӨВЛӨМЖ БОЛГОХ УДИРДЛАГЫН ЧИГЛЭЛ",
      aiHappeningBelow: "Техникийн гүйцэтгэл зорилтоос доогуур бөгөөд",
      aiHappeningOnTarget: "Техникийн гүйцэтгэл зорилтот түвшинд хүрч",
      aiWhyBelow:
        "Техникийн гүйцэтгэл зорилтоос тогтвортой доогуур байх нь үйлдвэрлэлийн гүйцэтгэл болон нэгж зардалд дарамт учруулж болзошгүй.",
      aiWhyOnTarget:
        "Техникийн тогтвортой гүйцэтгэлийг хадгалах нь үйлдвэрлэлийн төлөвлөгөө болон үйл ажиллагааны зардлыг хамгаална.",
      aiContributorAvailability: "Техникийн бэлэн байдлын зорилтын зөрүү",
      aiContributorUtilization: "Техникийн ашиглалтын зорилтын зөрүү",
      aiContributorConstraints: "Техникийн үйл ажиллагаа / засварын хязгаарлалт",
      aiManagementPriorityRecovery:
        "Зорилтоос доогуур техникийн KPI-г тогтворжуулж, үйл ажиллагааны хязгаарлалтыг баталгаажуулан хариуцагч болон хугацаатай сэргээх арга хэмжээ хэрэгжүүлэх.",
      aiManagementPriorityMaintain:
        "Одоогийн үйл ажиллагааны нөхцөлийг хадгалж, бэлэн байдал болон ашиглалтын сөрөг өөрчлөлтийг эрт хянах.",
      aiRecommendedActions: "AI зөвлөмжит арга хэмжээ",
      aiActionsDescription:
        "Удирдлагын анхаарлыг хэрэгжүүлэх боломжтой техникийн арга хэмжээ болгон хөрвүүлэх.",
      actionsCountLabel: "арга хэмжээ",
      actionAvailabilityTitle: "Техникийн бэлэн байдлын алдагдлыг шалгах",
      actionAvailabilityText:
        "Бэлэн байдлын хамгийн их алдагдлыг шалгаж, засварын эсвэл үйл ажиллагааны шалтгааныг баталгаажуулах.",
      actionUtilizationTitle: "Техникийн ашиглалтын хязгаарлалтыг шалгах",
      actionUtilizationText:
        "Ашиглалтын гүйцэтгэлийг шалгаж, бүтээмжит цагт нөлөөлж буй үйл ажиллагааны хязгаарлалтыг баталгаажуулах.",
      actionConstraintsTitle: "Техникийн үйл ажиллагааны хязгаарлалтыг баталгаажуулах",
      actionConstraintsText:
        "Техник, засвар, диспетчер болон үйл ажиллагааны хязгаарлалтыг баталгаажуулж, шаардлагатай арга хэмжээг хариуцуулах.",
      actionStabilityTitle: "Техникийн тогтвортой нөхцөлийг хадгалах",
      actionStabilityText:
        "Зорилтот гүйцэтгэлийг дэмжиж буй үйл ажиллагааны нөхцөлийг баталгаажуулж, үргэлжлүүлэн хянах.",
      priorityHigh: "Өндөр",
      priorityMedium: "Дунд",
      priorityNormal: "Хэвийн",
      createAction: "Арга хэмжээ үүсгэх",
      viewAction: "Арга хэмжээг харах",
      actionCreateError: "Удирдлагын арга хэмжээг үүсгэж чадсангүй.",
      actionStatusOpen: "Нээлттэй",
      actionStatusInProgress: "Хэрэгжиж байна",
      actionStatusCompleted: "Дууссан",
      actionStatusBlocked: "Саатсан",
      relatedExecutiveActions: "Холбогдох удирдлагын арга хэмжээ",
      relatedActionsDescription:
        "Техникийн зөвлөмжөөс үүссэн удирдлагын арга хэмжээний хэрэгжилтийг хянах.",
      openActionCenter: "Action Center нээх",
      relatedActionsLoadError: "Холбогдох удирдлагын арга хэмжээг ачаалж чадсангүй.",
      notStarted: "Эхлээгүй",
      beingExecuted: "Хэрэгжүүлж байна",
      successfullyClosed: "Амжилттай хаасан",
      requiresIntervention: "Анхаарал шаардлагатай",
      completion: "Хэрэгжилт",
      overallCompletion: "Нийт гүйцэтгэл",
      executiveActionCompletion: "Удирдлагын арга хэмжээний хэрэгжилт",
      actionsCompleted: "арга хэмжээ дууссан",
      dataSource: "Өгөгдлийн эх үүсвэр: Техникийн үйл ажиллагааны бүртгэл",
      lastUpdated: "Сүүлд шинэчилсэн",
      timezone: "Цагийн бүс",
    },
 
    plant: {
      title: "Баяжуулах үйлдвэрийн гүйцэтгэл",

      operationalIntelligence:
        "Үйл ажиллагааны мэдээлэл",

      pageDescription:
        "Боловсруулах хүчин чадал болон металл авалтын гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан үзүүлэлт.",

      reportingDate:
        "Тайлангийн огноо",

      unavailable:
        "Мэдээлэл байхгүй",

      unableToLoad:
        "Баяжуулах үйлдвэрийн гүйцэтгэлийн мэдээллийг ачаалж чадсангүй.",
      noDatasetAvailable:
        "Энэ үйл ажиллагаанд үйлдвэрийн өгөгдөл байхгүй байна.",
      metricsUnavailable:
        "Энэ үйл ажиллагааны одоогийн үйлдвэрийн KPI утгууд дутуу байна.",
      refreshPlantData: "Үйлдвэрийн мэдээллийг шинэчлэх",
      loadingPlantIntelligence: "Үйлдвэрийн мэдээллийг ачаалж байна...",
      unableToLoadTrend: "Үйлдвэрийн түүхэн мэдээллийг ачаалж чадсангүй.",
      loadingHistory: "Түүхэн мэдээлэл ачаалж байна...",
      backToDashboard: "Хяналтын самбар руу буцах",
      performanceHistory: "Үйлдвэрийн гүйцэтгэлийн түүх",
      trendRange: "Үйлдвэрийн чиг хандлагын хугацаа",
      thirtyDaySummary: "30 хоногийн хураангуй",
      ninetyDaySummary: "90 хоногийн хураангуй",
      oneYearSummary: "1 жилийн хураангуй",
      threeYearSummary: "3 жилийн хураангуй",
      fiveYearSummary: "5 жилийн хураангуй",
      chartActualAgainstTarget90:
        "бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 90 хоног",
      chartActualAgainstTarget1Y:
        "долоо хоногийн бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 1 жил",
      chartActualAgainstTarget3Y:
        "сарын бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 3 жил",
      chartActualAgainstTarget5Y:
        "сарын бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 5 жил",
      days: "хоног",
      day: "хоног",
      weeks: "долоо хоног",
      week: "долоо хоног",
      months: "сар",
      month: "сар",
      daysAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан хоног",
      weeksAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан долоо хоног",
      monthsAtOrAboveTarget: "Зорилтод хүрсэн эсвэл давсан сар",
      daysBelowTarget: "Зорилтоос доогуур хоног",
      weeksBelowTarget: "Зорилтоос доогуур долоо хоног",
      monthsBelowTarget: "Зорилтоос доогуур сар",
      averageAttainment: "Дундаж биелэлт",
      lastSevenDayTrend: "Сүүлийн 7 хоногийн чиг хандлага",
      lastFourWeekTrend: "Сүүлийн 4 долоо хоногийн чиг хандлага",
      lastThreeMonthTrend: "Сүүлийн 3 сарын чиг хандлага",
      comparedPreviousSevenDays: "Өмнөх 7 хоногтой харьцуулсан",
      comparedPreviousFourWeeks: "Өмнөх 4 долоо хоногтой харьцуулсан",
      comparedPreviousThreeMonths: "Өмнөх 3 сартай харьцуулсан",
      declining: "Буурч байна",
      stable: "Тогтвортой",
      aiConfidence: "AI итгэлцүүр",
      aiConfidenceHigh: "Өндөр",
      aiConfidenceModerate: "Дунд",
      aiConfidenceSupporting: "Боломжит үйлдвэрийн өгөгдөлд үндэслэв",
      aiExecutiveInsight: "AI удирдлагын дүгнэлт",
      aiInsightDescription:
        "Боломжит үйлдвэрийн өгөгдөлд үндэслэсэн удирдлагын түвшний дүгнэлт.",
      priorityLabel: "Анхаарах түвшин",
      aiPriority: {
        high: "Өндөр",
        medium: "Дунд",
        normal: "Хэвийн",
      },
      whatsHappening: "ЮУ БОЛЖ БАЙНА?",
      whyItMatters: "ЯАГААД ЧУХАЛ ВЭ?",
      likelyContributors: "БОЛОМЖИТ НӨЛӨӨЛӨГЧИД",
      managementPriority: "УДИРДЛАГЫН ТЭРГҮҮЛЭХ ЧИГЛЭЛ",
      recommendedManagementPriority: "ЗӨВЛӨМЖ БОЛГОХ УДИРДЛАГЫН ЧИГЛЭЛ",
      aiHappeningBelow: "Үйлдвэрийн гүйцэтгэл зорилтоос доогуур бөгөөд",
      aiHappeningOnTarget: "Үйлдвэрийн гүйцэтгэл зорилтот түвшинд хүрч",
      aiWhyBelow:
        "Үйлдвэрийн гүйцэтгэл зорилтоос тогтвортой доогуур байх нь боловсруулалтын хэмжээ, металлын гарц болон нэгж зардлын гүйцэтгэлд дарамт учруулж болзошгүй.",
      aiWhyOnTarget:
        "Үйлдвэрийн тогтвортой гүйцэтгэлийг хадгалах нь боловсруулалтын төлөвлөгөө, металлын гарц болон үйл ажиллагааны зардлыг хамгаална.",
      aiContributorThroughput: "Боловсруулах хүчин чадлын зорилтын зөрүү",
      aiContributorRecovery: "Металл авалтын зорилтын зөрүү",
      aiContributorConstraints: "Үйлдвэрийн бэлэн байдал / процессын хязгаарлалт",
      aiVerify: "Шалгах",
      aiManagementPriorityRecovery:
        "Зорилтоос доогуур үйлдвэрийн KPI-г тогтворжуулж, үйл ажиллагааны хязгаарлалтыг баталгаажуулан хариуцагч болон хугацаатай сэргээх арга хэмжээ хэрэгжүүлэх.",
      aiManagementPriorityMaintain:
        "Одоогийн үйл ажиллагааны нөхцөлийг хадгалж, боловсруулах хүчин чадал болон металл авалтын сөрөг өөрчлөлтийг эрт хянах.",
      aiEvidenceNote:
        "Бэлэн байдал, сул зогсолт болон процессын шалтгааныг холбогдох үйл ажиллагааны өгөгдлөөр баталгаажуулна.",
      aiRecommendedActions: "AI зөвлөмжит арга хэмжээ",
      aiActionsDescription:
        "Удирдлагын анхаарлыг хэрэгжүүлэх боломжтой үйлдвэрийн арга хэмжээ болгон хөрвүүлэх.",
      actionsCountLabel: "арга хэмжээ",
      actionThroughputTitle: "Үйлдвэрийн хүчин чадлын алдагдлыг шалгах",
      actionThroughputText:
        "Боловсруулах хүчин чадлын хамгийн их алдагдалтай хугацааг шалгаж, төлөвлөгөөтэй харьцуулсан үйл ажиллагааны шалтгааныг баталгаажуулах.",
      actionRecoveryTitle: "Үйлдвэрийн металл авалтын хүчин зүйлсийг шалгах",
      actionRecoveryText:
        "Металл авалтын гүйцэтгэл, процессын тогтвортой байдал болон боломжит үйл ажиллагааны үзүүлэлтийг шалгах.",
      actionConstraintsTitle: "Үйлдвэрийн үйл ажиллагааны хязгаарлалтыг баталгаажуулах",
      actionConstraintsText:
        "Үйлдвэрийн бэлэн байдал, сул зогсолт болон процессын хязгаарлалтыг баталгаажуулж, шаардлагатай арга хэмжээг хариуцуулах.",
      actionStabilityTitle: "Үйлдвэрийн тогтвортой нөхцөлийг хадгалах",
      actionStabilityText:
        "Зорилтот гүйцэтгэлийг дэмжиж буй үйл ажиллагааны нөхцөлийг баталгаажуулж, үргэлжлүүлэн хянах.",
      priorityHigh: "Өндөр",
      priorityMedium: "Дунд",
      priorityNormal: "Хэвийн",
      createAction: "Арга хэмжээ үүсгэх",
      viewAction: "Арга хэмжээг харах",
      actionCreateError: "Удирдлагын арга хэмжээг үүсгэж чадсангүй.",
      actionStatusOpen: "Нээлттэй",
      actionStatusInProgress: "Хэрэгжиж байна",
      actionStatusCompleted: "Дууссан",
      actionStatusBlocked: "Саатсан",
      relatedExecutiveActions: "Холбогдох удирдлагын арга хэмжээ",
      relatedActionsDescription:
        "Үйлдвэрийн зөвлөмжөөс үүссэн удирдлагын арга хэмжээний хэрэгжилтийг хянах.",
      openActionCenter: "Action Center нээх",
      loadingRelatedActions: "Холбогдох удирдлагын арга хэмжээг ачаалж байна...",
      relatedActionsLoadError: "Холбогдох удирдлагын арга хэмжээг ачаалж чадсангүй.",
      notStarted: "Эхлээгүй",
      beingExecuted: "Хэрэгжүүлж байна",
      successfullyClosed: "Амжилттай хаасан",
      requiresIntervention: "Анхаарал шаардлагатай",
      completion: "Хэрэгжилт",
      overallCompletion: "Нийт гүйцэтгэл",
      executiveActionCompletion: "Удирдлагын арга хэмжээний хэрэгжилт",
      actionsCompleted: "арга хэмжээ дууссан",

      plantKpi:
        "Үйлдвэрийн KPI",

      target:
        "Зорилтот түвшин",

      healthy:
        "Хэвийн",

      attentionRequired:
        "Анхаарал шаардлагатай",

      critical:
        "Ноцтой",

      plantOperatingStatus:
        "Баяжуулах үйлдвэрийн үйл ажиллагааны төлөв",

      combinedPerformanceDescription:
        "Боловсруулах хүчин чадал болон металл авалтын нэгдсэн гүйцэтгэл.",

      throughputPerformance:
        "Боловсруулах хүчин чадлын гүйцэтгэл",

      recovery:
        "Металл авалт",

      plantPerformance:
        "Үйлдвэрийн гүйцэтгэл",

      actual:
        "Гүйцэтгэл",

      variance:
        "Зөрүү",

      atOrAboveTarget:
        "Зорилтот түвшинд хүрсэн / давсан",

      belowTarget:
        "Зорилтот түвшнээс доогуур",

      actualAtOrAboveTarget:
        "Гүйцэтгэл ≥ Зорилт",

      actualBelowTarget:
        "Гүйцэтгэл < Зорилт",

      plantPerformanceTrend:
        "Үйлдвэрийн гүйцэтгэлийн чиг хандлага",

      chartActualAgainstTarget:
        "бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 30 хоног",

      throughput:
        "Боловсруулах хүчин чадал",

      throughputPlan:
        "Боловсруулалтын төлөвлөгөө",

      throughputActual:
        "Боловсруулалтын гүйцэтгэл",

      attainment: "Биелэлт",
      belowPlan: "Төлөвлөгөөнөөс доогуур",
      performanceSummary: "Гүйцэтгэлийн хураангуй",
      overallPerformance: "Нийт гүйцэтгэл",
      focusAreas: "Анхаарах чиглэлүүд",
      throughputGap: "Боловсруулах хүчин чадлын зөрүү",
      recoveryGap: "Металл авалтын зөрүү",
      monitoredAreas: "Хянаж буй чиглэлүүд",
      recentPerformance: "Сүүлийн үеийн гүйцэтгэл",
      improving: "Сайжирч байна",
      periodAverage: "Хугацааны дундаж",
      plantTarget: "Үйлдвэрийн зорилт",
      areasOnTarget: "Зорилтод хүрсэн чиглэлүүд",
      plantPerformanceStatus: "Үйлдвэрийн гүйцэтгэлийн төлөв",
      performanceBelowTarget: "Гүйцэтгэл зорилтоос доогуур",
      performanceOnTarget: "Гүйцэтгэл зорилтод хүрсэн",
      throughputKpi: "Боловсруулах хүчин чадлын KPI",
      recoveryKpi: "Металл авалтын KPI",
      vsTarget: "зорилттой харьцуулахад",
      noCriticalFocusAreas: "Ноцтой анхаарах чиглэл байхгүй",
      operatingWithinTargetRange: "Зорилтот хүрээнд ажиллаж байна",
      lastUpdated: "Сүүлийн шинэчлэлт",
      operationFallback: "Тохируулсан боловсруулах үйл ажиллагаа",
      dataSource: "Өгөгдөл: Үйлдвэрийн гүйцэтгэл",
      timezone: "Бүс цаг",
    },
 
    safety: {
      title: "Аюулгүй ажиллагаа",
      incidents: "Осол, зөрчил",
      nearMisses: "Осолд дөхсөн тохиолдол",
      criticalRisks: "Ноцтой эрсдэл",
      safetyScore: "Аюулгүй ажиллагааны үнэлгээ",

      operationalIntelligence: "Үйл ажиллагааны мэдээлэл",
      safetyPerformance: "Аюулгүй ажиллагааны гүйцэтгэл",
      pageDescription:
        "Аюулгүй ажиллагааны үнэлгээ, осол зөрчил, осолд дөхсөн тохиолдол болон ноцтой эрсдэлийн гүйцэтгэл.",
      reportingDate: "Тайлангийн огноо",
      unavailable: "Мэдээлэл байхгүй",
      refreshSafetyData: "Аюулгүй ажиллагааны мэдээллийг шинэчлэх",
      unableToLoad: "Аюулгүй ажиллагааны шинжилгээг ачаалж чадсангүй.",
      unableToLoadTrend: "Аюулгүй ажиллагааны түүхэн мэдээллийг ачаалж чадсангүй.",
      loadingHistory: "Аюулгүй ажиллагааны түүхэн мэдээллийг ачаалж байна...",
      noDatasetAvailable:
        "Энэ үйл ажиллагаанд аюулгүй ажиллагааны өгөгдөл байхгүй байна.",
      metricsUnavailable:
        "Энэ үйл ажиллагааны одоогийн аюулгүй ажиллагааны KPI утгууд дутуу байна.",
      trendRange: "Аюулгүй ажиллагааны чиг хандлагын хугацаа",
      thirtyDaySummary: "30 хоногийн аюулгүй ажиллагааны хураангуй",
      ninetyDaySummary: "90 хоногийн аюулгүй ажиллагааны хураангуй",
      oneYearSummary: "1 жилийн аюулгүй ажиллагааны хураангуй",
      threeYearSummary: "3 жилийн аюулгүй ажиллагааны хураангуй",
      fiveYearSummary: "5 жилийн аюулгүй ажиллагааны хураангуй",
      chartActualAgainstTarget30D:
        "өдөр тутмын бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 30 хоног",
      chartActualAgainstTarget90D:
        "өдөр тутмын бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 90 хоног",
      chartActualAgainstTarget1Y:
        "долоо хоногийн бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 1 жил",
      chartActualAgainstTarget3Y:
        "сарын бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 3 жил",
      chartActualAgainstTarget5Y:
        "сарын бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 5 жил",
      recentPeriodTrend: "Сүүлийн {count} хугацааны чиг хандлага",
      previousPeriodComparison:
        "Аюулгүй ажиллагааны үнэлгээг өмнөх {count} хугацаатай харьцуулсан.",
      pointsValue: "{value} нэгж",
      periodValue: "{count} хугацаа ({percent}%)",
      periodValueSingular: "{count} хугацаа ({percent}%)",
      rangeSection: "Хугацааны хүрээ",
      lastSevenDayTrend: "Сүүлийн 7 хоногийн чиг хандлага",
      lastFourWeekTrend: "Сүүлийн 4 долоо хоногийн чиг хандлага",
      lastThreeMonthTrend: "Сүүлийн 3 сарын чиг хандлага",
      previousSevenDaysComparison: "Өмнөх 7 хоногтой харьцуулсан.",
      previousFourWeeksComparison: "Өмнөх 4 долоо хоногтой харьцуулсан.",
      previousThreeMonthsComparison: "Өмнөх 3 сартай харьцуулсан.",
      backToDashboard: "Хяналтын самбар руу буцах",
      aiExecutiveInsight: "AI УДИРДЛАГЫН ДҮГНЭЛТ",
      aiInsightDescription:
        "Одоогийн аюулгүй ажиллагааны гүйцэтгэлийн дүрэмд суурилсан удирдлагын тайлбар.",
      priorityLabel: "Ач холбогдол",
      whatsHappening: "ЮУ БОЛЖ БАЙНА?",
      whyItMatters: "ЯАГААД ЧУХАЛ ВЭ?",
      likelyContributors: "БОЛЗОШГҮЙ НӨЛӨӨЛӨГЧИД",
      managementPriority: "УДИРДЛАГЫН ТЭРГҮҮЛЭХ ЧИГЛЭЛ",
      recommendedManagementPriority: "САНАЛ БОЛГОЖ БУЙ УДИРДЛАГЫН ЧИГЛЭЛ",
      aiRecommendedActions: "AI САНАЛ БОЛГОСОН АРГА ХЭМЖЭЭ",
      aiActionsDescription:
        "Одоогийн аюулгүй ажиллагааны үзүүлэлтээс тодорхойлсон хэрэгжихүйц арга хэмжээ.",
      actionsCountLabel: "арга хэмжээ",
      noCurrentSafetyExceptions: "Одоогийн аюулгүй ажиллагааны зөрүү илрээгүй",
      aiWhyCriticalRisk:
        "Нээлттэй ноцтой эрсдэлд яаралтай хариуцагч томилж, хяналтын үр нөлөөг баталгаажуулах шаардлагатай.",
      aiWhyIncident:
        "Бүртгэгдэх осол, зөрчилд удирдлагын хяналт хийж, залруулах арга хэмжээг баталгаажуулах шаардлагатай.",
      aiWhyBelowTarget:
        "Зорилтоос доогуур аюулгүй ажиллагааны үнэлгээ нь хяналтын гүйцэтгэл суларсныг илтгэж болзошгүй.",
      aiWhyControlled:
        "Одоогийн үзүүлэлтүүд хяналттай гүйцэтгэлийг харуулж байна; тогтмол баталгаажуулалт энэ түвшнийг хамгаална.",
      createAction: "Арга хэмжээ үүсгэх",
      viewAction: "Арга хэмжээг харах",
      actionCreateError: "Удирдлагын арга хэмжээг үүсгэж чадсангүй.",
      actionStatusOpen: "Нээлттэй",
      actionStatusInProgress: "Хэрэгжиж байна",
      actionStatusCompleted: "Дууссан",
      actionStatusBlocked: "Саатсан",
      relatedExecutiveActions: "Холбогдох удирдлагын арга хэмжээ",
      relatedActionsDescription:
        "Хадгалагдсан аюулгүй ажиллагааны арга хэмжээ болон тэдгээрийн хэрэгжилтийн төлөв.",
      openActionCenter: "Арга хэмжээний төвийг нээх",
      loadingRelatedActions: "Холбогдох удирдлагын арга хэмжээг ачаалж байна...",
      relatedActionsLoadError: "Аюулгүй ажиллагааны холбогдох арга хэмжээг ачаалж чадсангүй.",
      retry: "Дахин оролдох",
      notStarted: "Эхлээгүй",
      beingExecuted: "Хэрэгжүүлж байна",
      successfullyClosed: "Амжилттай хаасан",
      requiresIntervention: "Удирдлагын оролцоо шаардлагатай",
      completion: "Хэрэгжилт",
      overallCompletion: "Нийт гүйцэтгэл",
      executiveActionCompletion: "Удирдлагын арга хэмжээний хэрэгжилт",
      actionsCompleted: "арга хэмжээ дууссан",

      safetyOperatingStatus: "Аюулгүй ажиллагааны төлөв",
      attentionRequired: "Анхаарал шаардлагатай",
      controlled: "Хяналттай",
      monitor: "Хянах",
      statusDescriptionAttention:
        "Бүртгэгдэх осол, зөрчил эсвэл ноцтой эрсдэл илэрсэн тул удирдлагын анхаарал шаардлагатай.",
      statusDescriptionControlled:
        "Одоогоор бүртгэгдэх осол, зөрчил болон ноцтой эрсдэлгүй, аюулгүй ажиллагааны гүйцэтгэл хяналттай байна.",
      statusDescriptionMonitor:
        "Одоогоор осол, зөрчил болон ноцтой эрсдэлгүй боловч аюулгүй ажиллагааны үнэлгээ зорилтот түвшнээс доогуур байна.",

      atOrAboveTarget: "Зорилтот түвшинд хүрсэн / давсан",
      atOrAboveTargetCompact: "≥ Зорилт",
      belowTargetCompact: "< Зорилт",
      targetValue: "Зорилт {value}%",
      noRecordableIncidents: "Бүртгэгдэх осол, зөрчил байхгүй",
      managementAttentionRequired: "Удирдлагын анхаарал шаардлагатай",
      noNearMissesReported: "Осолд дөхсөн тохиолдол бүртгэгдээгүй",
      reviewAndLearn: "Шалгаж, сургамж авах",
      noOpenCriticalRisks: "Нээлттэй ноцтой эрсдэл байхгүй",
      immediateAttentionRequired: "Яаралтай анхаарал шаардлагатай",

      recordableIncidents: "Бүртгэгдэх осол, зөрчил",
      safetyPerformanceTrend: "Аюулгүй ажиллагааны гүйцэтгэлийн чиг хандлага",
      chartActualAgainstTarget:
        "бодит гүйцэтгэлийг зорилтот түвшинтэй харьцуулсан, сүүлийн 30 хоног",
      score: "Үнэлгээ",
      target: "Зорилт",
      actual: "Гүйцэтгэл",
      variance: "Зөрүү",
      atTarget: "Зорилтот түвшинд",
      aboveTarget: "Зорилтоос дээгүүр",
      actualAtOrAboveTarget: "Гүйцэтгэл ≥ Зорилт",
      actualBelowTarget: "Гүйцэтгэл < Зорилт",
      noIncidents: "Осол, зөрчил байхгүй",
      incidentRecorded: "Осол, зөрчил бүртгэгдсэн",
      noNearMisses: "Осолд дөхсөн тохиолдол байхгүй",
      noCriticalRisks: "Ноцтой эрсдэл байхгүй",
      criticalRiskPresent: "Ноцтой эрсдэл илэрсэн",

      loadingPerformance: "Аюулгүй ажиллагааны гүйцэтгэлийг ачаалж байна...",
      managementReviewRequired: "Удирдлагын хяналт шаардлагатай",
      periodsAtOrAboveTarget: "Зорилтод хүрсэн / давсан хугацаа",
      periodsBelowTarget: "Зорилтоос доогуур хугацаа",
      periodsCount: "{count} хугацаа",
      averageSafetyScore: "Аюулгүй ажиллагааны дундаж үнэлгээ",
      highestScore: "Хамгийн өндөр үнэлгээ",
      lowestScore: "Хамгийн бага үнэлгээ",
      improving: "Сайжирч байна",
      declining: "Буурч байна",
      reviewCriticalRisk: "Шийдвэрлээгүй ноцтой эрсдэлийг шалгах",
      reviewCriticalRiskDescription:
        "Хариуцагч, бууруулах хяналт болон тохирсон хаалтын хугацааг баталгаажуулна.",
      investigateNearMiss: "Осолд дөхсөн тохиолдлын давтамжийг судлах",
      investigateNearMissDescription:
        "Сүүлийн осолд дөхсөн тохиолдлуудыг шалгаж, давтагдсан шалтгаан эсвэл хяналтын сул талыг тодорхойлно.",
      verifyCriticalControls: "Ноцтой эрсдэлийн хяналтыг баталгаажуулах",
      verifyCriticalControlsDescription:
        "Аюулгүй ажиллагааны чухал хяналтууд үр дүнтэй, нотолгоо нь шинэчлэгдсэн эсэхийг баталгаажуулна.",
      highPriority: "Өндөр ач холбогдолтой",
      mediumPriority: "Дунд ач холбогдолтой",
      verification: "Баталгаажуулалт",
      currentPeriod: "Одоогийн хугацаа",
      chartLastThirtyPeriods:
        "бодит гүйцэтгэлийг зорилттой харьцуулсан, сүүлийн 30 хугацаа",
      belowTarget: "Зорилтоос доогуур",
      noTrendData: "Аюулгүй ажиллагааны чиг хандлагын өгөгдөл байхгүй.",
    },
 
    reports: {
      title: "Удирдлагын тайлан",
      headerDescription: "Уурхайн удирдлагын хуралд зориулсан удирдлагын тайлан, үйл ажиллагааны тойм, ТУЗ-ийн танилцуулга болон бүтэцтэй өгөгдлийн экспортыг үүсгэнэ.",
      pdfReports: "PDF тайлангууд",
      powerPointBoardPack: "PowerPoint удирдлагын багц",
      excelExport: "Excel экспорт",
      availableOutputs: "Боломжит гаралт",
      availableOutputsDescription: "Өдөр, долоо хоног, сар, PowerPoint болон Excel.",
      executiveBoardPack: "Удирдлагын Танилцуулгын Багц",
      executiveBoardPackSubtitle: "Удирдлагын үйл ажиллагааны тоймд зориулсан PowerPoint танилцуулга.",
      onDemand: "Шаардлагатай үед",
      newLabel: "ШИНЭ",
      dailyExecutiveReport: "Өдөр тутмын удирдлагын тайлан",
      dailyExecutiveReportSubtitle: "Уурхайн удирдлагын өдөр тутмын хуралд бэлэн хураангуй.",
      weeklyOperationsReport: "Долоо хоногийн үйл ажиллагааны тайлан",
      weeklyOperationsReportSubtitle: "Долоо хоногийн гүйцэтгэлийн хуралд зориулсан үйл ажиллагааны чиг хандлагын тойм.",
      monthlyKpiPack: "Сарын KPI багц",
      monthlyKpiPackSubtitle: "Сарын удирдлагын тоймд зориулсан KPI багц.",
      daily: "Өдөр тутам",
      weekly: "Долоо хоног бүр",
      monthly: "Сар бүр",
      includes: "Багтсан",
      executiveKpiSummary: "Удирдлагын KPI хураангуй",
      productionTrend: "Олборлолтын чиг хандлага",
      fleetPlantSafety: "Техник, үйлдвэр ба аюулгүй ажиллагаа",
      keyOperationalRisks: "Үйл ажиллагааны гол эрсдэлүүд",
      managementActions: "Удирдлагын арга хэмжээ",
      executiveRecommendations: "Удирдлагын зөвлөмж",
      executiveSummary: "Удирдлагын хураангуй",
      productionPerformance: "Олборлолтын гүйцэтгэл",
      fleetPlantStatus: "Техник ба үйлдвэрийн төлөв",
      safetyRiskOverview: "Аюулгүй ажиллагаа ба эрсдэлийн тойм",
      priorityActions: "Тэргүүлэх арга хэмжээ",
      weeklyKpiTrends: "Долоо хоногийн KPI чиг хандлага",
      departmentPerformance: "Хэлтсийн гүйцэтгэл",
      riskMovement: "Эрсдэлийн өөрчлөлт",
      aiRecommendations: "AI зөвлөмж",
      actionFollowUp: "Арга хэмжээний хяналт",
      mineHealthScore: "Уурхайн эрүүл мэндийн оноо",
      monthlyKpiSummary: "Сарын KPI хураангуй",
      productionVariance: "Олборлолтын хэлбэлзэл",
      riskRegister: "Эрсдэлийн бүртгэл",
      managementCommentary: "Удирдлагын тайлбар",
      generatePowerPoint: "PowerPoint үүсгэх",
      generatingPowerPoint: "PowerPoint үүсгэж байна...",
      generatePdf: "PDF үүсгэх",
      generatingPdf: "PDF үүсгэж байна...",
      exportExcel: "Excel экспортлох",
      generatingExcel: "Excel үүсгэж байна...",
      excelExportSubtitle: "Үйл ажиллагааны өгөгдлийг шинжилгээ, хуваалцах болон Power BI-д ашиглахаар экспортлоно.",
      summary: "Хураангуй",
      production: "Олборлолт",
      fleet: "Техник",
      plant: "Үйлдвэр",
      safety: "Аюулгүй ажиллагаа",
      maintenance: "Засвар үйлчилгээ",
      definitions: "Тодорхойлолт",
      reportHistory: "Тайлангийн түүх",
      reportHistoryDescription: "Mine Manager AI-аар саяхан үүсгэсэн удирдлагын тайлангууд.",
      refreshReportHistory: "Тайлангийн түүхийг шинэчлэх",
      loadingReportHistory: "Тайлангийн түүхийг ачаалж байна...",
      noReportHistory: "Тайлангийн түүх одоогоор алга",
      noReportHistoryDescription: "Эхний түүхийн бичлэгийг үүсгэхийн тулд PDF, PowerPoint эсвэл Excel тайлан үүсгэнэ үү.",
      report: "Тайлан",
      format: "Формат",
      mine: "Уурхай",
      generated: "Үүсгэсэн",
      size: "Хэмжээ",
      status: "Төлөв",
      unnamedReport: "Нэргүй тайлан",
      system: "Систем",
      done: "Дууссан",
      completed: "Дууссан",
      pending: "Хүлээгдэж байна",
      failed: "Амжилтгүй",
      unknown: "Тодорхойгүй",
      historyLoadError: "Тайлангийн түүхийг ачаалж чадсангүй. Backend ажиллаж байгаа эсэхийг шалгана уу.",
      reportGenerateError: "Тайлан үүсгэж чадсангүй. Backend ажиллаж байгаа эсэхийг шалгана уу.",
      sessionExpired: "Таны нэвтрэх хугацаа дууссан. Дахин нэвтэрнэ үү.",
      reportTypesCount: "6 ТӨРЛИЙН ТАЙЛАН",
      quarterlyPerformanceReport: "Улирлын гүйцэтгэлийн тайлан",
      annualPerformanceReport: "Жилийн гүйцэтгэлийн тайлан",
      generateReportHeading: "ТАЙЛАН ҮҮСГЭХ",
      generateReportDescription: "Удирдлагын тайлангийн төрөл болон хугацааг сонгоно уу.",
      quarterlyDescription: "Улирлын үйл ажиллагааны гүйцэтгэл ба төлөв",
      quarterlyFrequency: "Улирал бүр",
      quarterlyKpiPerformance: "Улирлын KPI гүйцэтгэл",
      trendVariance: "Хандлага ба зөрүү",
      riskOutlook: "Эрсдэл ба төлөв",
      annualDescription: "Жилийн үйл ажиллагааны гүйцэтгэл ба удирдлагын үнэлгээ",
      annualFrequency: "Жил бүр",
      annualKpiPerformance: "Жилийн KPI гүйцэтгэл",
      yearOverYearTrend: "Жил хоорондын хандлага",
      executiveReview: "Удирдлагын үнэлгээ",
      comingSoon: "Тун удахгүй",
      executiveIntelligence: "УДИРДЛАГЫН МЭДЭЭЛЭЛ",
      reportingCenter: "ТАЙЛАНГИЙН ТӨВ",
      reportingDate: "ТАЙЛАНГИЙН ОГНОО",
      refreshExecutiveReports: "Удирдлагын тайланг шинэчлэх",
      reportsLabel: "ТАЙЛАНГУУД",
      noReportPermission: "Танд энэ тайланг татах эрх байхгүй байна.",
      reportServiceError: "Тайлангийн үйлчилгээний алдаа гарлаа. Backend log-ийг шалгана уу.",
      powerPointSuccess: "Удирдлагын PowerPoint багц амжилттай үүслээ.",
      dailySuccess: "Өдөр тутмын удирдлагын тайлан амжилттай үүслээ.",
      weeklySuccess: "Долоо хоногийн үйл ажиллагааны тайлан амжилттай үүслээ.",
      monthlySuccess: "Сарын KPI багц амжилттай үүслээ.",
      excelSuccess: "Удирдлагын Excel файл амжилттай экспортлогдлоо.",
      excel: "Уурхайн Менежер AI Удирдлагын Экспорт",
      powerpoint: "Удирдлагын PowerPoint багц",
      history: "Тайлангийн түүх",
    },
 
    userManagement: {
      title: "Хэрэглэгчийн удирдлага", subtitle: "Компанийн хэрэглэгч, эрхийн түвшин болон бүртгэлийн төлөвийг удирдана.", newUser: "Шинэ хэрэглэгч",
      totalUsers: "Нийт хэрэглэгч", activeUsers: "Идэвхтэй хэрэглэгч", inactiveUsers: "Идэвхгүй хэрэглэгч", companyUsers: "Компанийн хэрэглэгчид",
      companyUsersDescription: "Таны одоогийн компанийн бүртгэлд хамаарах хэрэглэгчид.", loading: "Хэрэглэгчдийг уншиж байна...", emptyTitle: "Хэрэглэгч олдсонгүй",
      emptyDescription: "Хандалтыг удирдахын тулд компанийн анхны хэрэглэгчийг үүсгэнэ үү.", createUser: "Хэрэглэгч үүсгэх", name: "Нэр", email: "И-мэйл",
      role: "Эрх", status: "Төлөв", created: "Үүсгэсэн", actions: "Үйлдэл", userId: "Хэрэглэгчийн ID", active: "Идэвхтэй", inactive: "Идэвхгүй",
      manageUser: "{name}-г удирдах", editUser: "Хэрэглэгч засах", resetPassword: "Нууц үг шинэчлэх", deactivateUser: "Хэрэглэгч идэвхгүй болгох",
      activateUser: "Хэрэглэгч идэвхжүүлэх", createNewUser: "Шинэ хэрэглэгч үүсгэх", createDescription: "Одоогийн компанийн бүртгэлд хэрэглэгч нэмнэ.",
      closeCreateDialog: "Хэрэглэгч үүсгэх цонхыг хаах", fullName: "Бүтэн нэр", emailAddress: "И-мэйл хаяг", temporaryPassword: "Түр нууц үг",
      minimumCharacters: "Доод тал нь 8 тэмдэгт.", hidePassword: "Нууц үгийг нуух", showPassword: "Нууц үгийг харуулах",
      administrator: "Администратор", generalManager: "Ерөнхий менежер", mineManager: "Уурхайн менежер", superintendent: "Ахлах мэргэжилтэн", fuelAttendant: "Түлш олгогч", dispatcher: "Диспетчер", loadChecker: "Ачилтын бүртгэгч", viewer: "Үзэгч",
      createInfo: "Шинэ бүртгэл нэн даруй идэвхжинэ. Хэрэглэгч дээрх и-мэйл хаяг болон түр нууц үгээр нэвтрэх боломжтой.",
      creating: "Үүсгэж байна...", editDescription: "Хэрэглэгчийн мэдээлэл болон эрхийн түвшнийг шинэчилнэ.", closeEditDialog: "Хэрэглэгч засах цонхыг хаах",
      editInfo: "Энэ өөрчлөлт нь хэрэглэгчийн мэдээлэл болон эрхэд үйлчилнэ. Нууц үг эсвэл идэвхтэй төлөв өөрчлөгдөхгүй.",
      saving: "Хадгалж байна...", saveChanges: "Өөрчлөлтийг хадгалах", statusDescription: "Бүртгэлийн төлөвийн өөрчлөлтийг баталгаажуулна уу.",
      deactivateConfirm: "{name}-г идэвхгүй болгох уу? Энэ хэрэглэгч нэвтрэх боломжгүй болно.", activateConfirm: "{name}-г идэвхжүүлэх үү? Энэ хэрэглэгч дахин нэвтрэх боломжтой болно.",
      administratorWarning: "Компанийн удирдлагыг хариуцах өөр идэвхтэй администратор байгаа үед л администраторын бүртгэлийг идэвхгүй болгоно уу.",
      updating: "Шинэчилж байна...", deactivate: "Идэвхгүй болгох", activate: "Идэвхжүүлэх", resetDescription: "Энэ хэрэглэгчид шинэ түр нууц үг тохируулна.",
      closeResetDialog: "Нууц үг шинэчлэх цонхыг хаах", shareSecurely: "Түр нууц үгийг аюулгүй сувгаар дамжуулна уу.", newTemporaryPassword: "Шинэ түр нууц үг",
      hideNewPassword: "Шинэ нууц үгийг нуух", showNewPassword: "Шинэ нууц үгийг харуулах", confirmNewPassword: "Шинэ нууц үгийг баталгаажуулах",
      hideConfirmedPassword: "Баталгаажуулах нууц үгийг нуух", showConfirmedPassword: "Баталгаажуулах нууц үгийг харуулах",
      sessionWarning: "Одоо идэвхтэй сессүүдийн токен дуусах хүртэл хүчинтэй байж болно. Дараагийн нэвтрэлтэд шинэ нууц үг шаардагдана.",
      resetting: "Шинэчилж байна...", fullNameRequired: "Бүтэн нэр шаардлагатай.", fullNameMinimum: "Бүтэн нэр дор хаяж 2 тэмдэгттэй байна.",
      emailRequired: "И-мэйл хаяг шаардлагатай.", emailInvalid: "Хүчинтэй и-мэйл хаяг оруулна уу.", roleRequired: "Эрх шаардлагатай.",
      passwordRequired: "Нууц үг шаардлагатай.", passwordMinimum: "Нууц үг дор хаяж 8 тэмдэгттэй байна.", newPasswordRequired: "Шинэ нууц үг шаардлагатай.",
      passwordMaximum: "Нууц үг 128 тэмдэгтээс хэтрэхгүй байна.", confirmPasswordRequired: "Шинэ нууц үгийг баталгаажуулна уу.", passwordsMismatch: "Нууц үгс тохирохгүй байна.",
      loadError: "Хэрэглэгчдийн мэдээллийг ачаалж чадсангүй.", createdSuccess: "{name} амжилттай үүслээ.", createError: "Хэрэглэгч үүсгэж чадсангүй.",
      invalidSelection: "Хүчинтэй хэрэглэгч сонгогдоогүй байна.", updatedSuccess: "{name} амжилттай шинэчлэгдлээ.", updateError: "Хэрэглэгчийг шинэчилж чадсангүй.",
      activatedSuccess: "{name} амжилттай идэвхжлээ.", deactivatedSuccess: "{name} амжилттай идэвхгүй боллоо.", statusError: "Хэрэглэгчийн төлөвийг шинэчилж чадсангүй.",
      passwordResetSuccess: "{name}-ийн нууц үг амжилттай шинэчлэгдлээ.", passwordResetError: "Нууц үгийг шинэчилж чадсангүй.",
    },

    auditTrail: {
      title: "Үйлдлийн бүртгэл", subtitle: "Компанийн аюулгүй байдал болон захиргааны үйл ажиллагааг хянана.", loadError: "Үйлдлийн бүртгэлийг ачаалж чадсангүй.",
      totalLogs: "Нийт бүртгэл", successful: "Амжилттай", failed: "Амжилтгүй", todayActivity: "Өнөөдрийн үйл ажиллагаа", activityRecords: "Үйл ажиллагааны бүртгэл",
      recordCount: "{count} бүртгэл", recordsCount: "{count} бүртгэл", recordsAria: "Үйл ажиллагааны бүртгэл", dateTime: "Огноо ба цаг", actor: "Гүйцэтгэгч",
      action: "Үйлдэл", entity: "Объект", description: "Тайлбар", status: "Төлөв", loading: "Үйлдлийн бүртгэлийг уншиж байна...",
      emptyTitle: "Үйлдлийн бүртгэл олдсонгүй", emptyDescription: "Шүүлтүүр эсвэл огнооны мужийг өөрчилж үзнэ үү.", system: "Систем",
      createUser: "Хэрэглэгч үүсгэх", updateUser: "Хэрэглэгч шинэчлэх", activateUser: "Хэрэглэгч идэвхжүүлэх", deactivateUser: "Хэрэглэгч идэвхгүй болгох", resetPassword: "Нууц үг шинэчлэх",
      success: "Амжилттай", user: "Хэрэглэгч", allActions: "Бүх үйлдэл", allEntities: "Бүх объект", allStatuses: "Бүх төлөв",
      searchLabel: "Хайлт", searchPlaceholder: "Тайлбараас хайх", actorEmail: "Гүйцэтгэгчийн и-мэйл", startDate: "Эхлэх огноо", endDate: "Дуусах огноо", clearFilters: "Шүүлтүүр цэвэрлэх",
    },

    systemHealth: {
      title: "Системийн төлөв", subtitle: "Mine Manager AI платформын хяналт", checkingServices: "Mine Manager AI үйлчилгээнүүдийг шалгаж байна...", loadError: "Системийн төлөвийг ачаалж чадсангүй.",
      live: "Шууд", paused: "Түр зогссон", updatedAt: "{time}-д шинэчлэгдсэн", waitingFirstCheck: "Эхний шалгалтыг хүлээж байна", nextRefresh: "Дараагийн шинэчлэлт",
      autoRefresh: "Автомат шинэчлэлт", refreshing: "Шинэчилж байна...", systemOverview: "Системийн тойм",
      overviewDescription: "Үйлчилгээний одоогийн төлөв болон гүйцэтгэлийн үзүүлэлтүүд.", healthyServices: "Хэвийн үйлчилгээ", warnings: "Анхааруулга",
      servicesMonitored: "{count} үйлчилгээг хянаж байна", oneServiceAttention: "1 үйлчилгээ анхаарал шаардлагатай", servicesAttention: "{count} үйлчилгээ анхаарал шаардлагатай",
      averageCheck: "Дундаж шалгалт", averageCheckDescription: "Үйлчилгээ шалгах дундаж хугацаа", slowestService: "Хамгийн удаан үйлчилгээ", platformStatus: "Платформын төлөв",
      lastRealCheck: "Сүүлийн бодит шалгалт", responseSource: "Хариуны эх үүсвэр", cacheAge: "Кэшийн нас", cacheTtl: "Кэшийн TTL", environment: "Орчин",
      version: "Хувилбар", services: "Үйлчилгээ", checkDuration: "Шалгалтын хугацаа", apiResponseTime: "API хариуны хугацаа", checkPerformance: "Шалгалтын гүйцэтгэл",
      operationsSummary: "Системийн төлөвийн үйл ажиллагааны хураангуй", monitoring: "Хяналт", critical: "Ноцтой", slowestDuration: "Хамгийн удаан хугацаа",
      cachedResult: "Кэшлэгдсэн үр дүн", liveSystemCheck: "Системийн шууд шалгалт", cached: "Кэшлэгдсэн", liveCheck: "Шууд шалгалт",
      performanceStatus: "{status} гүйцэтгэл", performanceOutsideThreshold: "Үйлчилгээний гүйцэтгэл зөвлөсөн босгоос хэтэрсэн байна.",
      service: "Үйлчилгээ", noStatusInformation: "Төлөвийн мэдээлэл байхгүй", latency: "Саатал", provider: "Нийлүүлэгч", freeSpace: "Сул зай",
      usedSpace: "Ашигласан зай", totalSpace: "Нийт зай", freeSpacePercent: "Сул зай %", tablesLoaded: "Ачаалсан хүснэгт",
      noPerformanceStatus: "Гүйцэтгэлийн төлөв байхгүй", noActiveWarnings: "Идэвхтэй анхааруулга байхгүй", healthCheck: "Системийн төлөвийн шалгалт",
      performanceTimeline: "Гүйцэтгэлийн хугацааны шугам", performanceTimelineDescription: "Сүүлийн 30 системийн төлөвийн шалгалтын хариуны хугацааны хандлага.",
      checksCount: "{count} / 30 шалгалт", overallCheck: "Ерөнхий шалгалт", databaseLatency: "Өгөгдлийн сангийн саатал", demoDataCheck: "Демо өгөгдлийн шалгалт", demoData: "Демо өгөгдөл",
      noPerformanceHistory: "Гүйцэтгэлийн түүх хараахан байхгүй", noPerformanceHistoryDescription: "Эхний амжилттай хүсэлтийн дараа шалгалтын түүх харагдаж, автомат болон гараар шинэчлэх бүрд үргэлжлэн бүрдэнэ.",
      unknownTime: "Цаг тодорхойгүй", healthEvent: "Системийн төлөвийн үйл явдал", noIncidentInformation: "Нэмэлт үйл явдлын мэдээлэл байхгүй.",
      incidentTimeline: "Үйл явдлын хугацааны шугам", incidentTimelineDescription: "Үйлчилгээний төлөвийн сүүлийн өөрчлөлт болон сэргэлт.", eventsCount: "{count} үйл явдал",
      showingEvents: "Нийт {total} үйл явдлаас сүүлийн {visible}-г харуулж байна.", clearIncidentHistory: "Үйл явдлын түүхийг цэвэрлэх", noIncidents: "Үйл явдал бүртгэгдээгүй",
      noIncidentsDescription: "Хяналтын шинэчлэлт ирэхэд үйлчилгээний анхааруулга, ноцтой өөрчлөлт болон сэргэлт энд харагдана.",
      serviceAttention: "Үйлчилгээ анхаарал шаардлагатай.", currentLatency: "{message} Одоогийн саатал: {latency} мс.", enteredState: "{service} үйлчилгээ {status} төлөвт шилжлээ",
      serviceRecovered: "{service} үйлчилгээ сэргэлээ", returnedHealthy: "Үйлчилгээ хэвийн төлөвт шилжлээ.",
      incident_warning: "Анхааруулга", incident_unhealthy: "Ноцтой", incident_recovered: "Сэргэсэн", incident_healthy: "Хэвийн", incident_info: "Мэдээлэл",
      status_healthy: "Хэвийн", status_warning: "Анхааруулга", status_unhealthy: "Хэвийн бус", status_unknown: "Тодорхойгүй",
    },

    supportDiagnostics: {
      title: "Системийн оношилгоо", subtitle: "Ажиллах орчин, өгөгдлийн сан, хадгалалт, лог, системийн төлөв болон нэвтрүүлэлтийн бэлэн байдлыг шалгана.",
      loading: "Системийн оношилгоог уншиж байна...", loadError: "Системийн оношилгоог ачаалж чадсангүй.", download: "Оношилгоог татах", downloaded: "Оношилгоо татагдлаа: {filename}",
      downloadError: "Системийн оношилгоог татаж чадсангүй.", securityNotice: "Нууц мэдээллийг энэ оношилгооны тайланд оруулаагүй.",
      overallStatus: "Ерөнхий төлөв", database: "Өгөгдлийн сан", storage: "Хадгалалт", runtimeDirectories: "Ажиллах орчны хавтаснууд",
      applicationInformation: "Аппликейшний мэдээлэл", runtimeEnvironment: "Одоогийн ажиллах орчин", application: "Аппликейшн", version: "Хувилбар",
      environment: "Орчин", debugEnabled: "Debug идэвхтэй", serverTime: "Серверийн цаг", operatingSystem: "Үйлдлийн систем", processId: "Процессын ID",
      databaseUser: "Өгөгдлийн сангийн хэрэглэгч", serverVersion: "Серверийн хувилбар", alembicRevision: "Alembic хувилбар", responseTime: "Хариу өгөх хугацаа", sslExpected: "SSL шаардлагатай",
      diskStorage: "Дискний хадгалалт", path: "Зам", total: "Нийт", used: "Ашигласан", free: "Сул", freeUnit: "сул", systemHealth: "Системийн төлөв",
      checkedAt: "Шалгасан цаг", cached: "Кэшлэгдсэн", cacheAge: "Кэшийн нас", slowestService: "Хамгийн удаан үйлчилгээ", deploymentReadiness: "Нэвтрүүлэлтийн бэлэн байдал",
      readinessScore: "Бэлэн байдлын үнэлгээ", passed: "Тэнцсэн", warnings: "Анхааруулга", failed: "Амжилтгүй", applicationLogs: "Аппликейшний лог",
      logDirectory: "Логийн хавтас", logFiles: "Лог файл", recentEntries: "Сүүлийн бичлэг", filesystemReadiness: "Аппликейшний файлын системийн бэлэн байдал",
      dependencies: "Хамаарал", packageVersions: "Суулгасан backend багцын хувилбар", generated: "Үүсгэсэн", duration: "Үргэлжилсэн хугацаа", unknown: "Тодорхойгүй",
      status_healthy: "Хэвийн", status_available: "Боломжтой", status_warning: "Анхааруулга", status_failed: "Амжилтгүй",
      status_not_configured: "Тохируулаагүй", status_not_available: "Боломжгүй",
    },

    securityConfiguration: {
      title: "Аюулгүй байдлын тохиргооны төв", eyebrow: "Аюулгүй байдал ба байгууллагын бэлэн байдал",
      subtitle: "Нэвтрүүлэлтийн бэлэн байдал, аюулгүй байдлын хяналт, системийн хамаарал болон үйлдвэрлэлийн тохиргоог шалгана.",
      checking: "Нэвтрүүлэлтийн бэлэн байдлыг шалгаж байна", checkingDescription: "Аюулгүй байдал, өгөгдлийн сан, файлын систем, хамаарал болон үйл ажиллагааны тохиргоог шалгаж байна.",
      unavailable: "Бэлэн байдлын шалгалт боломжгүй", tryAgain: "Дахин оролдох", loadError: "Нэвтрүүлэлтийн бэлэн байдлын тайланг ачаалж чадсангүй.",
      refreshing: "Шинэчилж байна...", refreshChecks: "Шалгалтыг шинэчлэх", deploymentStatus: "Нэвтрүүлэлтийн төлөв", unknown: "Тодорхойгүй", ready: "Бэлэн",
      lastChecked: "Сүүлд шалгасан", passed: "Тэнцсэн", warnings: "Анхааруулга", failed: "Амжилтгүй", immediateAttention: "Яаралтай анхаарах",
      blockingIssues: "Хориглож буй асуудал", systemValidation: "Системийн баталгаажуулалт", readinessChecks: "Бэлэн байдлын шалгалт", checks: "шалгалт",
      category_application: "Аппликейшн", category_security: "Аюулгүй байдал", category_database: "Өгөгдлийн сан", category_filesystem: "Файлын систем",
      category_dependencies: "Хамаарал", category_operations: "Үйл ажиллагаа", optional: "Сонголттой", recommendedAction: "Зөвлөсөн арга хэмжээ",
      configurationActions: "Тохиргооны арга хэмжээ", recommendedActions: "Зөвлөсөн арга хэмжээнүүд", noRecommendations: "Нээлттэй зөвлөмж байхгүй",
      noRecommendationsDescription: "Одоогийн нэвтрүүлэлтийн тохиргоо бүх зөвлөсөн бэлэн байдлын шалгалтыг давсан.",
      deploymentEnvironment: "Нэвтрүүлэлтийн орчин", runtimeInformation: "Ажиллах орчны мэдээлэл", environment: "Орчин",
      operatingSystem: "Үйлдлийн систем", architecture: "Архитектур", status_pass: "Тэнцсэн", status_warning: "Анхааруулга", status_fail: "Амжилтгүй",
      status_ready: "Бэлэн", status_not_ready: "Бэлэн бус", status_pilot_ready: "Туршилтад бэлэн", status_production_ready: "Үйлдвэрлэлд бэлэн", status_unknown: "Тодорхойгүй",
    },

    settings: {
      title: "Тохиргоо",
      company: "Компани",
      mine: "Уурхай",
      language: "Хэл",
      timezone: "Цагийн бүс",
      configuration: "Тохиргоо",
      configurationCenter: "Тохиргооны төв",
      pageDescription:
        "Брэнд, уурхайн тохиргоо, KPI зорилт, ээлж болон анхааруулах босгыг удирдана.",
      organization: "Байгууллага",
      configured: "Тохируулсан",
      active: "Идэвхтэй",
      inactive: "Идэвхгүй",
      live: "Ажиллаж байна",
      theme: "Загвар",
      alerts: "Анхааруулга",
      shifts: "Ээлжүүд",
      kpiTargets: "KPI зорилтууд",
      alertThresholds: "Анхааруулах босго",
      siteLocation: "Байршил",
      whiteLabelColor: "Брэндийн өнгө",
      warningCriticalLimits: "Анхааруулах болон ноцтой босго",
      configuredCount: "{count} тохируулсан",
      saveSuccess: "Тохиргоо амжилттай хадгалагдлаа.",
      saveError: "Тохиргоог хадгалж чадсангүй.",
      companyInformation: "Компанийн мэдээлэл",
      companyDescription:
        "Байгууллагын нэр, лого, хэл болон цагийн бүсийг тохируулна.",
      companyName: "Компанийн нэр",
      companyLogo: "Компанийн лого",
      uploadLogo: "Лого оруулах",
      companyLogoPreview: "Компанийн логоны урьдчилсан харагдац",
      currentLogo: "Одоогийн лого",
      newLogoSelected: "Шинэ лого сонгосон",
      mineInformation: "Уурхайн мэдээлэл",
      mineDescription: "Уурхайн үйл ажиллагааны мэдээллийг тохируулна.",
      mineName: "Уурхайн нэр",
      siteCode: "Талбайн код",
      location: "Байршил",
      mineType: "Уурхайн төрөл",
      shiftPattern: "Ээлжийн хуваарь",
      operatingHours: "Ажиллах цаг",
      calendarType: "Хуанлийн төрөл",
      themeWhiteLabel: "Загвар ба брэнд",
      themeDescription:
        "Бэлэн загвар сонгох эсвэл брэндийн өнгийг тохируулна.",
      themePresets: "Бэлэн загварууд",
      greenTheme: "Ногоон загвар",
      blueTheme: "Цэнхэр загвар",
      orangeTheme: "Улбар шар загвар",
      purpleTheme: "Нил ягаан загвар",
      darkTheme: "Бараан загвар",
      primaryColor: "Үндсэн өнгө",
      secondaryColor: "Туслах өнгө",
      shiftConfiguration: "Ээлжийн тохиргоо",
      shiftConfigurationDescription:
        "Ээлжийн нэр, эхлэх ба дуусах цаг, идэвхтэй төлөвийг удирдана.",
      shift: "Ээлж",
      shiftName: "Ээлжийн нэр",
      startTime: "Эхлэх цаг",
      endTime: "Дуусах цаг",
      shiftType: "Ээлжийн төрөл",
      activeShift: "Идэвхтэй ээлж",
      kpiTargetManagement: "KPI зорилтын удирдлага",
      kpiTargetDescription:
        "Үйл ажиллагааны KPI зорилт болон анхааруулах, ноцтой босгыг тохируулна.",
      kpiName: "KPI нэр",
      category: "Ангилал",
      targetValue: "Зорилтот утга",
      unit: "Нэгж",
      warningThreshold: "Анхааруулах босго",
      criticalThreshold: "Ноцтой босго",
      direction: "Чиглэл",
      alertThresholdManagement: "Анхааруулгын босгын удирдлага",
      alertThresholdDescription:
        "Эрсдэлийн хөдөлгүүрийн анхааруулах болон ноцтой хязгаарыг тохируулна.",
      alert: "Анхааруулга",
      alertName: "Анхааруулгын нэр",
      warningValue: "Анхааруулах утга",
      criticalValue: "Ноцтой утга",
      alertLevel: "Анхааруулгын түвшин",
      reset: "Буцаах",
      saving: "Хадгалж байна...",
      saveChanges: "Өөрчлөлтийг хадгалах",
      liveConfigurationPreview: "Тохиргооны шууд урьдчилсан харагдац",
      logoPreview: "Логоны урьдчилсан харагдац",
      brandPreviewLogo: "Брэндийн логоны урьдчилсан харагдац",
      previewDescription: "Хэрэглэгчдэд харагдах байдал",
      primaryAction: "Үндсэн үйлдэл",
      activeNavigationHighlight: "Идэвхтэй цэс / KPI онцлол",
      companyNameFallback: "Компанийн нэр",
      mineNameFallback: "Уурхайн нэр",
      englishDisplayName: "Англи Харагдах Нэр",
      mongolianDisplayName: "Монгол Харагдах Нэр",
      companyEnglishDisplayHelp:
        "Англи хэл дээрх дэлгэц болон тайланд ашиглана. Хоосон үлдээвэл үндсэн компанийн нэрийг ашиглана.",
      companyMongolianDisplayHelp:
        "Монгол хэл дээрх дэлгэц болон тайланд ашиглана. Хоосон үлдээвэл үндсэн компанийн нэрийг ашиглана.",
      mineEnglishDisplayHelp:
        "Уурхай/үйл ажиллагааны англи харагдах нэр. Хоосон үлдээвэл үндсэн нэрийг ашиглана.",
      mineMongolianDisplayHelp:
        "Уурхай/үйл ажиллагааны монгол харагдах нэр. Хоосон үлдээвэл үндсэн нэрийг ашиглана.",
    },
  },
};
 
// Fuel Management strings live in their own file.
translations.EN.fuel = fuelTranslations.EN;
translations.MN.fuel = fuelTranslations.MN;

// Mine Dispatch strings live in their own file.
translations.EN.dispatch = dispatchTranslations.EN;
translations.MN.dispatch = dispatchTranslations.MN;

// Data Management strings live in their own file.
translations.EN.data = dataTranslations.EN;
translations.MN.data = dataTranslations.MN;

export default translations;
