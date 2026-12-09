import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
};

const DIAS_TOLERANCIA = 3;

function responder(status: number, body: Record<string, unknown>) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

function formatarDataBR(isoDate: string): string {
  const [ano, mes, dia] = isoDate.split("-");
  return `${dia}/${mes}/${ano}`;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  if (req.method !== "POST") {
    return responder(405, { valida: false, mensagem: "Método não permitido." });
  }

  try {
    const { chave_licenca, hwid } = await req.json();

    if (!chave_licenca || !hwid) {
      return responder(400, {
        valida: false,
        mensagem: "Parâmetros 'chave_licenca' e 'hwid' são obrigatórios.",
      });
    }

    const supabaseUrl = Deno.env.get("SUPABASE_URL")!;
    const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
    const supabase = createClient(supabaseUrl, serviceRoleKey);

    const { data: licenca, error } = await supabase
      .from("licencas")
      .select("id, chave_licenca, hwid, ativo, data_validade")
      .eq("chave_licenca", String(chave_licenca).trim())
      .maybeSingle();

    if (error) {
      console.error("Erro ao consultar licença:", error);
      return responder(500, { valida: false, mensagem: "Erro interno ao consultar licença." });
    }

    if (!licenca) {
      return responder(404, { valida: false, mensagem: "Chave de licença não encontrada." });
    }

    if (!licenca.ativo) {
      return responder(403, {
        valida: false,
        mensagem: "Assinatura inativa. Entre em contato com o suporte.",
      });
    }

    const hwidAtual = String(hwid).trim();

    // Primeiro uso: vincula automaticamente o HWID à licença
    if (!licenca.hwid) {
      const { error: updateError } = await supabase
        .from("licencas")
        .update({
          hwid: hwidAtual,
          ultimo_acesso_em: new Date().toISOString(),
        })
        .eq("id", licenca.id);

      if (updateError) {
        console.error("Erro ao vincular HWID:", updateError);
        return responder(500, { valida: false, mensagem: "Erro ao vincular computador à licença." });
      }
    } else if (licenca.hwid !== hwidAtual) {
      return responder(403, {
        valida: false,
        mensagem: "Esta licença já está vinculada a outro computador.",
      });
    } else {
      await supabase
        .from("licencas")
        .update({ ultimo_acesso_em: new Date().toISOString() })
        .eq("id", licenca.id);
    }

    // Validação de data no servidor (fuso de Brasília)
    const hojeStr = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Sao_Paulo",
    }).format(new Date());

    const hojeMs = Date.parse(`${hojeStr}T00:00:00Z`);
    const validadeMs = Date.parse(`${licenca.data_validade}T00:00:00Z`);
    const diasAtraso = Math.floor((hojeMs - validadeMs) / 86400000);

    if (diasAtraso > DIAS_TOLERANCIA) {
      return responder(403, {
        valida: false,
        data_validade: licenca.data_validade,
        mensagem: `Assinatura vencida em ${formatarDataBR(licenca.data_validade)}. Regularize seu pagamento para continuar.`,
      });
    }

    if (diasAtraso > 0) {
      const diasRestantes = DIAS_TOLERANCIA - diasAtraso;
      return responder(200, {
        valida: true,
        em_tolerancia: true,
        dias_restantes_tolerancia: diasRestantes,
        data_validade: licenca.data_validade,
        mensagem: `Sua assinatura venceu em ${formatarDataBR(licenca.data_validade)}. Você está no período de tolerância (restam ${diasRestantes} dia(s) antes do bloqueio).`,
      });
    }

    return responder(200, {
      valida: true,
      em_tolerancia: false,
      data_validade: licenca.data_validade,
      mensagem: "Licença válida.",
    });
  } catch (err) {
    console.error("Erro inesperado:", err);
    return responder(400, { valida: false, mensagem: "Requisição inválida." });
  }
});
