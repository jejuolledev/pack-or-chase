/// REST API for Pack or Chase, mounted at /packlist/api.
/// The route list below is also the source of /packlist/api/openapi.json, so the
/// documentation page can never drift from the code (InterSystems idea DPI-I-767).
Class PackList.REST Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

Parameter HandleCorsRequest = 1;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/today" Method="GET" Call="Today"/>
<Route Url="/lots/next" Method="GET" Call="NextLot"/>
<Route Url="/suppliers" Method="GET" Call="Suppliers"/>
<Route Url="/zones" Method="GET" Call="Zones"/>
<Route Url="/issues/sync" Method="POST" Call="SyncIssues"/>
<Route Url="/issues/:uid/close" Method="POST" Call="CloseIssue"/>
<Route Url="/openapi.json" Method="GET" Call="OpenAPI"/>
</Routes>
}

/// The first screen: to-do lines (PACK, CHASE, CALL, PULL, COVER, BUY), each tied to an SCO issue, plus dashboard numbers.
/// Query: on=YYYY-MM-DD (the day Sam plans for, default 2026-12-14).
ClassMethod Today() As %Status
{
    return ..Send(..Svc().today(..Arg("on")))
}

/// Task 2. The lot of a product that expires next and can still ship. Expired lots and lots with 21 days or less left are skipped, each with its reason.
/// Query: product=PART004 (required), qty=number (optional, returns a pick list across lots), on=YYYY-MM-DD.
ClassMethod NextLot() As %Status
{
    if ..Arg("product") = "" { return ..Send({"error":"product is required, for example ?product=PART004"}.%ToJSON(), 400) }
    set res = ..Svc()."next_lot"(..Arg("product"), ..Arg("qty"), ..Arg("on"))
    return ..Send(res."__getitem__"(0), res."__getitem__"(1))
}

/// Task 1. On-time delivery per supplier, counted against the delivery date requested on the purchase order and against the supplier's own promise, plus the same split read from SCO's SupplyShipmentCube.
ClassMethod Suppliers() As %Status
{
    return ..Send(..Svc().suppliers())
}

/// Task 3. Hours when outside air would push each storage zone over 65% relative humidity, from the dew point. Says where the weather came from (mock, live or recorded).
/// Query: on=YYYY-MM-DD.
ClassMethod Zones() As %Status
{
    return ..Send(..Svc().zones(..Arg("on")))
}

/// Re-read weather and data, then create or update one SCO issue per to-do line. Issues Sam closed stay closed.
/// Query: on=YYYY-MM-DD.
ClassMethod SyncIssues() As %Status
{
    return ..Send(..Svc()."sync_issues"(..Arg("on")))
}

/// Close one Pack or Chase issue in SCO, with Sam's note. Body (optional): {"note":"Called Cocoa Ridge, truck at 2pm"}.
ClassMethod CloseIssue(uid As %String) As %String
{
    set note = ""
    try { set note = {}.%FromJSON(%request.Content).note } catch {}
    set res = ..Svc()."close_issue"(uid, note)
    return ..Send(res."__getitem__"(0), res."__getitem__"(1))
}

/// This document. Built at request time from the UrlMap and the comments above each method.
ClassMethod OpenAPI() As %Status
{
    set spec = {"openapi":"3.0.3","info":{"title":"Pack or Chase API","version":"1.0.0",
        "description":"Generated from PackList.REST at request time."},
        "servers":[{"url":"/packlist/api"}],"paths":{}}
    set routes = ##class(%Dictionary.XDataDefinition).%OpenId($classname()_"||UrlMap").Data
    set xml = routes.Read(32000)
    set pos = 0
    for {
        set pos = $find(xml, "<Route ", pos) quit:'pos
        set tag = $piece($extract(xml, pos, *), "/>", 1)
        set url = $piece($piece(tag, "Url=""", 2), """"), verb = $zconvert($piece($piece(tag, "Method=""", 2), """"), "L")
        set call = $piece($piece(tag, "Call=""", 2), """")
        set m = ##class(%Dictionary.MethodDefinition).%OpenId($classname()_"||"_call)
        set doc = $select($isobject(m): $translate(m.Description, $char(13,10), "  "), 1: "")
        set path = "", params = []
        for i = 1:1:$length(url, "/") {
            set seg = $piece(url, "/", i)
            if $extract(seg) = ":" {
                set seg = "{"_$extract(seg, 2, *)_"}"
                do params.%Push({"name":($extract(seg, 2, *-1)),"in":"path","required":true,"schema":{"type":"string"}})
            }
            set path = path_$select(i > 1: "/", 1: "")_seg
        }
        for q = "on", "product", "qty" {
            if doc [ (q_"=") { do params.%Push({"name":(q),"in":"query","required":(q = "product"),"schema":{"type":"string"}}) }
        }
        if 'spec.paths.%IsDefined(path) { do spec.paths.%Set(path, {}) }
        do spec.paths.%Get(path).%Set(verb, {"summary":($piece(doc, ".", 1)),"description":(doc),"operationId":(call),
            "parameters":(params),"responses":{"200":{"description":"JSON"}}})
    }
    return ..Send(spec.%ToJSON())
}

ClassMethod Svc() As %SYS.Python
{
    return ##class(PackList.Setup).Py("packlist.service")
}

ClassMethod Arg(name As %String) As %String
{
    return $get(%request.Data(name, 1))
}

ClassMethod Send(json As %String, status As %Integer = 200) As %Status
{
    set %response.Status = $case(+status, 200: "200 OK", 400: "400 Bad Request", 404: "404 Not Found", : status)
    write json
    return $$$OK
}

}
