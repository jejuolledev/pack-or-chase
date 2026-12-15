/// Install and glue code. The planning logic lives in Python (packlist package).
Class PackList.Setup
{

/// Fixed commit of the contest dataset (isc-chlangle/sc-developer-contest-setup).
Parameter DATASETCOMMIT = "90f15b90705043aab2cd79092db925acc3604a62";

/// Called by IPM (module.xml) or by hand: do ##class(PackList.Setup).Install("/home/irisowner/app")
ClassMethod Install(root As %String = "/home/irisowner/app") As %Status
{
    set ^PackList("root") = root
    kill ^PackList("installed")
    write !,"Pack or Chase: loading the CrunchCo dataset into SC_Data"
    set counts = ..Py("packlist.sco_load")."load_from"(root, ..#DATASETCOMMIT)
    write !,counts
    write !,"Building SupplyShipmentCube"
    $$$ThrowOnError(##class(%DeepSee.Utils).%BuildCube("SupplyShipmentCube", 0, 0))
    write !,"Defining the KPIs"
    do ..DefineKPIs()
    write !,"Creating one SCO issue per line on the first screen"
    write !,..Py("packlist.service")."sync_issues"("")
    $$$ThrowOnError(..WebApps(root))
    set ^PackList("installed") = 1
    write !,"Done. Open http://localhost:52773/packlist/",!
    return $$$OK
}

/// The python package, with the app folder on sys.path.
ClassMethod Py(module As %String) As %SYS.Python
{
    set sys = ##class(%SYS.Python).Import("sys")
    set dir = $get(^PackList("root"), "/home/irisowner/app")_"/python"
    if 'sys.path."__contains__"(dir) { do sys.path.insert(0, dir) }
    return ##class(%SYS.Python).Import(module)
}

/// The two KPIs Sam watches, defined through SCO's own KPI service so they show in SCO.
ClassMethod DefineKPIs()
{
    do ..FakeHttp()
    set late = {"name":"SupplierLateDeliveries","label":"Late supplier deliveries (%)",
        "description":"Delivered supply shipments that arrived after the delivery date requested on the purchase order",
        "type":"DeepSee","status":"Active","baseObject":"SupplyShipment","issueKpi":false,
        "watchingThreshold":10,"warningThreshold":30,"defaultIssueSeverity":2,
        "deepseeKpiSpec":{"cube":"SupplyShipmentCube","namespace":"SC","valueType":"percentage",
            "baseConditions":["[actualTimeOfArrival].[value].&[Delivered]"],
            "kpiConditions":["[actualVsRequestedDelivery].[status].&[Late]"],
            "kpiDimensions":[{"name":"supplier","label":"Supplier","cubeDimension":"[supplier].[name]"}]}}
    set open = {"name":"OpenSupplyShipmentsPastRequest","label":"Open supply shipments past the PO date (%)",
        "description":"Shipments still on the road whose ETA is after the delivery date requested on the purchase order",
        "type":"DeepSee","status":"Active","baseObject":"SupplyShipment","issueKpi":false,
        "watchingThreshold":10,"warningThreshold":30,"defaultIssueSeverity":2,
        "deepseeKpiSpec":{"cube":"SupplyShipmentCube","namespace":"SC","valueType":"percentage",
            "baseConditions":["[status].[status].&[Shipped]"],
            "kpiConditions":["[estimatedVsRequestedDelivery].[status].&[Late]"],
            "kpiDimensions":[{"name":"supplier","label":"Supplier","cubeDimension":"[supplier].[name]"}]}}
    for k = late, open {
        do ##class(SC.Core.API.KPI.KpiApiImpl).DeleteKpiDefinition(k.name)
        set r = ##class(SC.Core.API.KPI.KpiApiImpl).CreateKpiDefinition(k)
    }
}

/// SCO's API classes write to %response and read %request. Give them stand-ins outside a web call.
ClassMethod FakeHttp()
{
    if '$isobject($get(%response)) { set %response = ##class(%CSP.Response).%New() }
    if '$isobject($get(%request)) { set %request = ##class(%CSP.Request).%New() }
}

/// Create or update one issue through SCO's issue API. Takes and returns JSON text.
ClassMethod UpsertIssue(json As %String) As %String
{
    do ..FakeHttp()
    set body = {}.%FromJSON(json)
    if ##class(SC.Data.Issue).uidIndexExists(body.uid) {
        set old = ##class(SC.Data.Issue).uidIndexOpen(body.uid)
        // Sam closed it already: keep his decision, only refresh the text.
        if old.status = "closed" { do body.%Remove("status") } else { set body.status = "open" }
        set res = ##class(SC.Core.API.Data.IssueApiImpl).UpdateIssue(body.uid, body)
    } else {
        set body.status = "open"
        set res = ##class(SC.Core.API.Data.IssueApiImpl).CreateIssue(body)
    }
    return ..AsJSON(res)
}

ClassMethod CloseIssue(uid As %String, note As %String) As %String
{
    do ..FakeHttp()
    set res = ##class(SC.Core.API.Data.IssueApiImpl).UpdateIssue(uid,
        {"status":"closed","resolutionType":"manual","resolutionNote":(note),"resolutionUser":($select($username="UnknownUser":"Pack or Chase screen",1:$username))})
    return ..AsJSON(res)
}

/// SCO's API methods return a dynamic object or JSON text; always hand back JSON text.
ClassMethod AsJSON(res) As %String
{
    if $isobject(res) { return res.%ToJSON() }
    try { return {}.%FromJSON(res).%ToJSON() } catch { return {"Status":"Error","Message":(res)}.%ToJSON() }
}

/// Run an MDX query; returns {"columns":[...],"rows":[{"label":..,"values":[..]}]}.
ClassMethod MDX(mdx As %String) As %String
{
    set rs = ##class(%DeepSee.ResultSet).%ExecuteDirect(mdx, , .sc)
    $$$ThrowOnError(sc)
    set out = {"columns":[],"rows":[]}
    set nc = rs.%GetColumnCount(), nr = rs.%GetRowCount()
    for c = 1:1:nc { kill l do rs.%GetOrdinalLabel(.l, 1, c) do out.columns.%Push($get(l(1))) }
    for r = 1:1:nr {
        kill l do rs.%GetOrdinalLabel(.l, 2, r)
        set row = {"label":($get(l(1))),"values":[]}
        for c = 1:1:nc { do row.values.%Push(+rs.%GetOrdinalValue(c, r)) }
        do out.rows.%Push(row)
    }
    return out.%ToJSON()
}

/// /packlist (page) and /packlist/api (REST) in namespace SC.
ClassMethod WebApps(root As %String) As %Status
{
    set ns = $namespace
    new $namespace
    set $namespace = "%SYS"
    for name = "/packlist/api", "/packlist" {
        if ##class(Security.Applications).Exists(name) { do ##class(Security.Applications).Delete(name) }
    }
    set p("NameSpace") = ns, p("Enabled") = 1, p("AutheEnabled") = 64, p("MatchRoles") = ":%All",
      p("DispatchClass") = "PackList.REST", p("Description") = "Pack or Chase REST API"
    $$$ThrowOnError(##class(Security.Applications).Create("/packlist/api", .p))
    kill p
    set p("NameSpace") = ns, p("Enabled") = 1, p("AutheEnabled") = 64, p("Path") = root_"/web/",
      p("Description") = "Pack or Chase first screen", p("ServeFiles") = 1
    $$$ThrowOnError(##class(Security.Applications).Create("/packlist", .p))
    return $$$OK
}

}
