-- Exercise the actual bindings with fake windows, without touching a session.
local bindings, events, messages, windows = {}, {}, {}, {}
local function window(id, rank, active)
    local w = { address = "0x" .. id, stable_id = id, focus_history_id = rank,
        workspace = {}, accepts_input = true, mapped = true, active = active }
    table.insert(windows, w)
    return w
end

local current = window("a", 0, true)
local browser = window("b", 1)
local game = window("c", 2)
browser.accepts_input = false
browser.workspace.has_fullscreen = true
game.floating, game.fullscreen = true, 0
window("d", 3).pinned = true
window("e", 4).hidden = true
window("f", 5).workspace.special = true
window("g", 6).class = "xembedsniproxy"

local focused, raised
hl = {
    bind = function(key, fn) bindings[key] = fn end,
    on = function(event, fn) events[event] = fn end,
    get_active_window = function() return current end,
    get_active_monitor = function() return { id = 1 } end,
    get_windows = function() return windows end,
    get_window = function(selector)
        for _, w in ipairs(windows) do
            if selector == "address:" .. w.address then return w end
        end
    end,
    dsp = {
        event = function(msg) return function() table.insert(messages, msg) end end,
        focus = function(opts) return function() focused = opts.window end end,
        window = { alter_zorder = function(opts) return function() raised = opts.window end end },
    },
    dispatch = function(fn) fn() end,
}
local switcher = require("config.switcher")
local nextWindow, prevWindow = bindings["ALT + Tab"], bindings["ALT + SHIFT + Tab"]
local release = events["input.keyboard.key"]

nextWindow()
assert(messages[#messages] == "window-preview:show:1:2:a,b,c")
release(23, 0, 0)
assert(focused == nil)
nextWindow()
prevWindow()
release(64, 0, 0)
assert(focused == browser and messages[#messages] == "window-preview:hide")

focused = nil
prevWindow()
bindings["ALT + Escape"]()
release(64, 0, 0)
assert(focused == nil)
prevWindow()
release(108, 0, 0)
assert(focused == game and raised == game)

focused = nil
nextWindow()
browser.stable_id = "new"
release(64, 0, 0)
assert(focused == nil, "do not select a replacement at a reused address")
nextWindow()
switcher.finish(false, 3)
assert(focused == game)
print("Switcher binding tests passed")
