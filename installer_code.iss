[Code]
procedure KillRunningFrogPaper();
var
  ResultCode: Integer;
begin
  // FrogPaper keeps a tray icon, so closing the window does not quit the
  // process - and a running EXE cannot be overwritten. Without this the
  // installer registers the new version but queues the payload for
  // replace-on-reboot, so the app still reports the old version.
  Exec('taskkill.exe', '/f /im FrogPaper.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  KillRunningFrogPaper();
  Result := '';
end;
