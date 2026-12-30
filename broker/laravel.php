<?php
// Sonda do Laravel usada pela publicação do FYE HUB. Roda como o usuário do próprio site, nunca como root.
// Compila as telas alteradas e abre, por dentro, as páginas que as usam. Nada é gravado: a transação do banco é desfeita,
// sessão e cache ficam na memória e chamadas HTTP saem simuladas. Só saem daqui situação e marcas encontradas, nunca o conteúdo da página.
error_reporting(0); ini_set('display_errors', '0');
$q = json_decode(stream_get_contents(STDIN), true); $app = rtrim($argv[1], '/'); $sai = ['compila' => [], 'paginas' => []];
register_shutdown_function(function () use (&$sai) { $e = error_get_last(); if ($e && in_array($e['type'], [E_ERROR, E_PARSE, E_COMPILE_ERROR, E_CORE_ERROR])) $sai['fatal'] = $e['message']; while (ob_get_level()) ob_end_clean(); echo "\nFYE:" . json_encode($sai, JSON_INVALID_UTF8_SUBSTITUTE); });
ob_start(); chdir($app);
$curto = fn($e) => mb_substr(get_class($e) . ': ' . $e->getMessage() . ' em ' . str_replace($app . '/', '', $e->getFile()) . ':' . $e->getLine(), 0, 600);
try {
    require $app . '/vendor/autoload.php'; $a = (function ($d) { return require $d . '/bootstrap/app.php'; })($app);
    $a->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();
    config(['session.driver' => 'array', 'cache.default' => 'array', 'mail.default' => 'array', 'logging.default' => 'null', 'logging.channels.null' => ['driver' => 'monolog', 'handler' => Monolog\Handler\NullHandler::class], 'app.debug' => false]);
    Illuminate\Support\Facades\Http::fake();
    foreach ($q['telas'] as $f) {
        try { if (is_file("$app/$f")) token_get_all(Illuminate\Support\Facades\Blade::compileString(file_get_contents("$app/$f")), TOKEN_PARSE); }
        catch (Throwable $e) { $sai['compila'][] = ['arquivo' => $f, 'erro' => get_class($e) . ': ' . $e->getMessage() . ' (linha ' . $e->getLine() . ')']; }
    }
    // telas alteradas e as que as incluem ou estendem
    $nomes = []; foreach ($q['telas'] as $f) if (str_starts_with($f, 'resources/views/')) $nomes[str_replace('/', '.', substr($f, 16, -10))] = 1;
    $todas = []; if ($nomes) foreach (new RecursiveIteratorIterator(new RecursiveDirectoryIterator("$app/resources/views", FilesystemIterator::SKIP_DOTS)) as $x) if (str_ends_with($x, '.blade.php')) $todas[str_replace('/', '.', substr($x, strlen("$app/resources/views/"), -10))] = file_get_contents($x);
    $cita = function ($t, $ns) { foreach ($ns as $n => $_) if (str_contains($t, "'$n'") || str_contains($t, "\"$n\"") || (str_starts_with($n, 'components.') && str_contains($t, '<x-' . substr($n, 11)))) return true; return false; };
    for ($i = 0; $i < 3; $i++) foreach ($todas as $n => $t) if (!isset($nomes[$n]) && $cita($t, $nomes)) $nomes[$n] = 1;
    $uris = $q['paginas'];
    if ($nomes) foreach (Illuminate\Support\Facades\Route::getRoutes() as $r) {
        if (count($uris) >= 6) break;
        if (!in_array('GET', $r->methods()) || str_contains($r->uri(), '{') || preg_match('~logout|sair|delete|remov|exclu|submit|callback|webhook|cron|claim|resgat|pay|pag|deposit|saque|withdraw|export|run|clear|migrat~i', $r->uri())) continue;
        try {
            $u = $r->getAction('uses'); $m = is_string($u) && str_contains($u, '@') ? new ReflectionMethod(...explode('@', $u)) : ($u instanceof Closure ? new ReflectionFunction($u) : null);
            if (!$m || !$m->getFileName()) continue;
            if ($cita(implode('', array_slice(file($m->getFileName()), $m->getStartLine() - 1, $m->getEndLine() - $m->getStartLine() + 1)), $nomes)) $uris[] = '/' . ltrim($r->uri(), '/');
        } catch (Throwable $e) {}
    }
    foreach (array_slice(array_unique($uris), 0, 6) as $uri) {
        foreach (['asc', 'desc'] as $ordem) {
            $n = ob_get_level(); $b = null; $er = null; $s = 0;
            try {
                foreach (array_keys(config('database.connections')) as $c) if ($c === config('database.default')) Illuminate\Support\Facades\DB::connection($c)->beginTransaction();
                foreach (config('auth.guards') as $g => $c) if (($c['driver'] ?? '') === 'session') try {
                    $mod = config("auth.providers.{$c['provider']}.model"); $us = $mod ? $mod::query()->orderBy((new $mod)->getKeyName(), $ordem)->first() : null; if ($us) Illuminate\Support\Facades\Auth::guard($g)->setUser($us); } catch (Throwable $e) {}
                $req = Illuminate\Http\Request::create($q['base'] . $uri, 'GET'); $k = $a->make(Illuminate\Contracts\Http\Kernel::class); $res = $k->handle($req); $s = $res->getStatusCode(); $b = (string) $res->getContent();
                if ($s >= 500 && isset($res->exception) && $res->exception) $er = $curto($res->exception);
            } catch (Throwable $e) { $s = 500; $er = $curto($e); }
            finally { try { Illuminate\Support\Facades\DB::rollBack(0); } catch (Throwable $e) {} while (ob_get_level() > $n) ob_end_clean(); }
            if ($s < 300 || $s >= 400) break;   // redirecionou: tenta com outro usuário antes de desistir
        }
        $sai['paginas'][] = ['uri' => $uri, 'status' => $s, 'erro' => $er, 'marcas' => array_values(array_filter(array_keys($q['marcas']), fn($i) => $s < 300 && str_contains((string) $b, $q['marcas'][$i])))];
    }
} catch (Throwable $e) { $sai['fatal'] = $curto($e); }
