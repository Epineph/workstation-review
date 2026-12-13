-- Optional after/plugin file for NvChad or Neovim 0.11+.
-- Loading it only registers commands. No shell, network, or installer is run.
-- A tab opens in the current Neovim directory. Check :pwd before launching.
local function launch(program, args, is_agent)
  local exe = vim.fn.exepath(program)
  if exe == "" then
    vim.notify(program .. " is missing from PATH", vim.log.levels.ERROR)
    return
  end

  local root = vim.fn.getcwd()
  local argv = vim.list_extend({ exe }, args)
  if is_agent then
    local prompt = ("Start %s in\n%s\nusing\n%s?"):format(program, root, exe)
    local controller = vim.fn.expand("~/.local/bin/workstation-agent")
    if vim.fn.has("linux") == 1 and vim.fn.executable(controller) == 1 then
      prompt = prompt .. "\nRequest shutdown protection during work via CLI hooks?"
      argv = vim.list_extend({ controller, program }, args)
    else
      prompt = prompt .. "\nThe shutdown helper is absent. Start unprotected?"
    end
    if vim.fn.confirm(prompt, "&No\n&Yes", 1) ~= 2 then
      return
    end
  end

  -- Use an argument list. A filename must never become part of a shell command.
  vim.cmd("tabnew")
  local ok, job = pcall(vim.fn.jobstart, argv, { term = true, cwd = root })
  if not ok or job <= 0 then
    vim.cmd("tabclose")
    vim.notify("Could not start " .. program, vim.log.levels.ERROR)
    return
  end
  vim.cmd("startinsert")
end

local function register(name, fn, description)
  if vim.fn.exists(":" .. name) == 0 then
    vim.api.nvim_create_user_command(name, fn, { desc = description })
  end
end

register("ProjectR", function()
  launch("R", { "--no-save", "--no-restore" }, false)
end, "Start a native R console")

register("ProjectRFile", function()
  local file = vim.api.nvim_buf_get_name(0)
  if vim.bo.modified or not file:match("%.[rR]$") or vim.fn.filereadable(file) == 0 then
    vim.notify("Save a .R file first", vim.log.levels.WARN)
    return
  end
  launch("Rscript", { file }, false)
end, "Run this saved R script")

register("ProjectCodex", function()
  launch("codex", {}, true)
end, "Ask before starting the Codex CLI")

register("ProjectCopilot", function()
  launch("copilot", {}, true)
end, "Ask before starting the GitHub Copilot CLI")
