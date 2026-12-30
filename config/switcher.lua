-- Keep switching inside Hyprland. The thumbnail overlay only draws the selection.
local switcher = {}
hl.on("hyprland.start", function()
    hl.exec_cmd("systemctl --user start hypr-window-preview.service")
end)

-- A workspace switch can briefly focus its last window before a new one
-- opens. Remember the last settled focus so one press returns to the source.
local current, previous
hl.on("window.active", function(w)
    if not w then return end
    local id = w.stable_id
    hl.timer(function()
        local active = hl.get_active_window()
        if active and active.stable_id == id and current ~= id then
            previous, current = current, id
        end
    end, {timeout = 40, type = "oneshot"})
end)

local order, index, monitor
local function notify(message)
    hl.dispatch(hl.dsp.event("window-preview:" .. message))
end

local function collect()
    local windows = {}
    for _, w in ipairs(hl.get_windows({ mapped = true })) do
        local ws = w.workspace
        -- A fullscreen window temporarily blocks input to the windows behind it.
        if ws and not ws.special and not w.hidden and not w.pinned
            and w.class ~= "xembedsniproxy" and (w.accepts_input or ws.has_fullscreen) then
            table.insert(windows, w)
        end
    end
    local function rank(w)
        if w.active then return -2 end
        if w.stable_id == previous then return -1 end
        return w.focus_history_id
    end
    table.sort(windows, function(a, b) return rank(a) < rank(b) end)
    local list = {}
    for i, w in ipairs(windows) do
        list[i] = { selector = "address:" .. w.address, id = w.stable_id }
    end
    return list
end

local function resolve(item)
    local w = item and hl.get_window(item.selector)
    if w and w.stable_id == item.id and w.mapped and not w.hidden then return w end
end

function switcher.finish(cancel, clicked)
    if not order then return end
    local target = resolve(order[clicked or index])
    order, index, monitor = nil, nil, nil
    notify("hide")
    if cancel or not target then return end
    hl.dispatch(hl.dsp.focus({ window = target }))
    if target.floating and target.fullscreen == 0 then
        hl.dispatch(hl.dsp.window.alter_zorder({ window = target, mode = "top" }))
    end
end

function switcher.step(reverse)
    if not order then
        order = collect()
        local m = hl.get_active_monitor()
        monitor = m and m.id or 0
        index = hl.get_active_window() and 1 or (reverse and 1 or 0)
    end
    for _ = 1, #order do
        index = (index - 1 + (reverse and -1 or 1)) % #order + 1
        if resolve(order[index]) then
            local ids = {}
            for i, item in ipairs(order) do ids[i] = item.id end
            notify("show:" .. monitor .. ":" .. index .. ":" .. table.concat(ids, ","))
            return
        end
    end
    switcher.finish(true)
end

hl.bind("ALT + Tab", function() switcher.step(false) end)
hl.bind("ALT + SHIFT + Tab", function() switcher.step(true) end)
hl.bind("ALT + Escape", function() switcher.finish(true) end)
hl.bind("ALT + SHIFT + Escape", function() switcher.finish(true) end)
hl.on("input.keyboard.key", function(code, _, state)
    if order and state == 0 and (code == 64 or code == 108) then switcher.finish(false) end
end)
hl.on("config.unload", function() if order then notify("hide") end end)
return switcher
