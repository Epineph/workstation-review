-- Optional lazy.nvim spec for an NvChad starter importing "plugins".
-- Review R.nvim prerequisites before adding this to lua/plugins/.
-- The first R file can trigger compilation and R package installation.
return {
  {
    "R-nvim/R.nvim",
    lazy = false,
    submodules = true,
    config = function()
      require("r").setup({
        R_app = "R",
        R_cmd = "R",
        R_args = { "--quiet", "--no-save", "--no-restore" },
        auto_start = "no",
        setwd = "nvim",
      })
    end,
  },
}
